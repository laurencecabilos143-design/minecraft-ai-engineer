"""SQLite-backed, version-aware knowledge storage with FTS5 search."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

from mcai.errors import KnowledgeError

from .embeddings import cosine_similarity, deserialize_vector, serialize_vector
from .query import QueryAnalysis, analyze_query
from .ranking import normalize_scores, rank_results

from .models import (
    IngestResult,
    KnowledgeDocument,
    Loader,
    SearchResult,
    SourceRecord,
    SourceType,
    Verification,
    isoformat_z,
    normalize_loader,
    normalize_source_type,
    normalize_verification,
    normalize_version,
    utc_now,
)

SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    publisher TEXT NOT NULL DEFAULT '',
    minecraft_version TEXT NOT NULL,
    version_family TEXT NOT NULL,
    loader TEXT NOT NULL,
    verification TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    published_at TEXT,
    content_hash TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(url, minecraft_version, loader)
);

CREATE INDEX IF NOT EXISTS idx_sources_version
    ON sources(minecraft_version, version_family);
CREATE INDEX IF NOT EXISTS idx_sources_loader ON sources(loader);
CREATE INDEX IF NOT EXISTS idx_sources_type ON sources(source_type);
CREATE INDEX IF NOT EXISTS idx_sources_verification ON sources(verification);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL UNIQUE REFERENCES sources(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    UNIQUE(document_id, ordinal)
);

CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text,
    tokenize='porter unicode61'
);

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    dimensions INTEGER NOT NULL,
    vector BLOB NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (chunk_id, provider, model)
);

CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_provider
    ON chunk_embeddings(provider, model);
"""


def build_match_query(
    query: str,
    *,
    extra_terms: Sequence[str] = (),
    phrases: Sequence[str] = (),
) -> str:
    """Build a safe FTS5 OR-query from free text and optional expansions."""
    tokens = re.findall(r"[A-Za-z0-9_]+", query or "")
    tokens.extend(
        token
        for term in extra_terms
        for token in re.findall(r"[A-Za-z0-9_]+", term or "")
    )
    unique_tokens = list(dict.fromkeys(tokens))
    safe_phrases = [
        " ".join(re.findall(r"[A-Za-z0-9_]+", phrase or ""))
        for phrase in phrases
    ]
    safe_phrases = [phrase for phrase in safe_phrases if phrase]
    if not unique_tokens and not safe_phrases:
        raise KnowledgeError("query must contain at least one word")
    parts = [f'"{token}"' for token in unique_tokens]
    parts.extend(f'"{phrase}"' for phrase in dict.fromkeys(safe_phrases))
    return " OR ".join(parts)


class KnowledgeStore:
    """A local SQLite knowledge base with full-text search."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self.initialize()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    @property
    def schema_version(self) -> int:
        return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def initialize(self) -> None:
        self._conn.executescript(_SCHEMA)
        current = self.schema_version
        if current > SCHEMA_VERSION:
            raise KnowledgeError(
                f"knowledge database schema {current} is newer than supported {SCHEMA_VERSION}"
            )
        if current < SCHEMA_VERSION:
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "KnowledgeStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _insert_chunks(self, document_id: int, chunks: Sequence[str]) -> None:
        for ordinal, text in enumerate(chunks):
            cursor = self._conn.execute(
                "INSERT INTO chunks (document_id, ordinal, text, char_count) "
                "VALUES (?, ?, ?, ?)",
                (document_id, ordinal, text, len(text)),
            )
            self._conn.execute(
                "INSERT INTO chunks_fts (rowid, text) VALUES (?, ?)",
                (cursor.lastrowid, text),
            )

    def _delete_chunks(self, document_id: int) -> None:
        self._conn.execute(
            "DELETE FROM chunk_embeddings WHERE chunk_id IN "
            "(SELECT id FROM chunks WHERE document_id = ?)",
            (document_id,),
        )
        self._conn.execute(
            "DELETE FROM chunks_fts WHERE rowid IN "
            "(SELECT id FROM chunks WHERE document_id = ?)",
            (document_id,),
        )
        self._conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))

    def _chunk_count(self, source_id: int) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS count FROM chunks c "
            "JOIN documents d ON d.id = c.document_id WHERE d.source_id = ?",
            (source_id,),
        ).fetchone()
        return int(row["count"])

    def ingest(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[str],
    ) -> IngestResult:
        cleaned_chunks = [chunk.strip() for chunk in chunks if chunk and chunk.strip()]
        if not cleaned_chunks:
            raise KnowledgeError("document produced no chunks")

        now = isoformat_z(utc_now())
        retrieved_at = isoformat_z(document.retrieved_at)
        published_at = (
            isoformat_z(document.published_at) if document.published_at else None
        )
        metadata_json = json.dumps(
            document.metadata, sort_keys=True, ensure_ascii=False, default=str
        )

        with self._conn:
            row = self._conn.execute(
                "SELECT id, content_hash FROM sources "
                "WHERE url = ? AND minecraft_version = ? AND loader = ?",
                (document.url, document.minecraft_version, document.loader.value),
            ).fetchone()

            if row is None:
                cursor = self._conn.execute(
                    """
                    INSERT INTO sources (
                        url, title, source_type, publisher, minecraft_version,
                        version_family, loader, verification, retrieved_at,
                        published_at, content_hash, metadata_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        document.url,
                        document.title,
                        document.source_type.value,
                        document.publisher,
                        document.minecraft_version,
                        document.version_family,
                        document.loader.value,
                        document.verification.value,
                        retrieved_at,
                        published_at,
                        document.content_hash,
                        metadata_json,
                        now,
                        now,
                    ),
                )
                source_id = int(cursor.lastrowid)
                doc_cursor = self._conn.execute(
                    "INSERT INTO documents "
                    "(source_id, content, content_hash, char_count, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        source_id,
                        document.content,
                        document.content_hash,
                        len(document.content),
                        now,
                        now,
                    ),
                )
                self._insert_chunks(int(doc_cursor.lastrowid), cleaned_chunks)
                status = "created"
                chunk_count = len(cleaned_chunks)
            else:
                source_id = int(row["id"])
                same_content = row["content_hash"] == document.content_hash
                self._conn.execute(
                    """
                    UPDATE sources SET
                        title = ?, source_type = ?, publisher = ?,
                        verification = ?, retrieved_at = ?, published_at = ?,
                        content_hash = ?, metadata_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        document.title,
                        document.source_type.value,
                        document.publisher,
                        document.verification.value,
                        retrieved_at,
                        published_at,
                        document.content_hash,
                        metadata_json,
                        now,
                        source_id,
                    ),
                )
                doc_row = self._conn.execute(
                    "SELECT id FROM documents WHERE source_id = ?", (source_id,)
                ).fetchone()
                if doc_row is None:
                    doc_cursor = self._conn.execute(
                        "INSERT INTO documents "
                        "(source_id, content, content_hash, char_count, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            source_id,
                            document.content,
                            document.content_hash,
                            len(document.content),
                            now,
                            now,
                        ),
                    )
                    document_id = int(doc_cursor.lastrowid)
                    self._insert_chunks(document_id, cleaned_chunks)
                    status = "updated"
                    chunk_count = len(cleaned_chunks)
                elif same_content:
                    self._conn.execute(
                        "UPDATE documents SET updated_at = ? WHERE id = ?",
                        (now, int(doc_row["id"])),
                    )
                    status = "unchanged"
                    chunk_count = self._chunk_count(source_id)
                else:
                    document_id = int(doc_row["id"])
                    self._delete_chunks(document_id)
                    self._conn.execute(
                        "UPDATE documents SET content = ?, content_hash = ?, "
                        "char_count = ?, updated_at = ? WHERE id = ?",
                        (
                            document.content,
                            document.content_hash,
                            len(document.content),
                            now,
                            document_id,
                        ),
                    )
                    self._insert_chunks(document_id, cleaned_chunks)
                    status = "updated"
                    chunk_count = len(cleaned_chunks)

        return IngestResult(
            source_id=source_id,
            url=document.url,
            title=document.title,
            status=status,
            chunks=chunk_count,
            content_chars=len(document.content),
            retrieved_at=retrieved_at,
        )

    @staticmethod
    def _filter_clauses(
        *,
        version: str | None,
        loader: Loader | str | None,
        source_type: SourceType | str | None,
        verification: Verification | str | None,
        strict_filters: bool,
    ) -> tuple[list[str], list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if version:
            info = normalize_version(version)
            if strict_filters:
                clauses.append("s.minecraft_version = ?")
                params.append(info.exact)
            else:
                clauses.append(
                    "(s.minecraft_version = ? OR s.version_family = ? "
                    "OR s.minecraft_version = 'general')"
                )
                params.extend([info.exact, info.family])
        if loader:
            loader_value = normalize_loader(loader).value
            if strict_filters:
                clauses.append("s.loader = ?")
                params.append(loader_value)
            else:
                clauses.append(
                    "(s.loader = ? OR s.loader = 'general' OR s.loader = 'vanilla')"
                )
                params.append(loader_value)
        if source_type:
            clauses.append("s.source_type = ?")
            params.append(normalize_source_type(source_type).value)
        if verification:
            clauses.append("s.verification = ?")
            params.append(normalize_verification(verification).value)
        return clauses, params

    @staticmethod
    def _row_to_search_result(
        row: sqlite3.Row, *, score: float, retrieval: str
    ) -> SearchResult:
        return SearchResult(
            chunk_id=int(row["chunk_id"]),
            source_id=int(row["source_id"]),
            title=row["title"],
            url=row["url"],
            publisher=row["publisher"],
            source_type=SourceType(row["source_type"]),
            minecraft_version=row["minecraft_version"],
            loader=Loader(row["loader"]),
            verification=Verification(row["verification"]),
            retrieved_at=row["retrieved_at"],
            text=row["text"],
            score=score,
            retrieval=retrieval,
        )

    def _search_fts(
        self,
        query: str,
        *,
        version: str | None = None,
        loader: Loader | str | None = None,
        source_type: SourceType | str | None = None,
        verification: Verification | str | None = None,
        limit: int = 10,
        strict_filters: bool = False,
        analysis: QueryAnalysis | None = None,
    ) -> list[SearchResult]:
        analysis = analysis or analyze_query(query)
        match_query = build_match_query(
            query,
            extra_terms=analysis.expanded_terms,
            phrases=analysis.phrases,
        )
        clauses, params = self._filter_clauses(
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            strict_filters=strict_filters,
        )
        sql = [
            "SELECT c.id AS chunk_id, c.text, s.id AS source_id, s.title, s.url,",
            "s.publisher, s.source_type, s.minecraft_version, s.loader,",
            "s.verification, s.retrieved_at, bm25(chunks_fts) AS rank",
            "FROM chunks_fts",
            "JOIN chunks c ON c.id = chunks_fts.rowid",
            "JOIN documents d ON d.id = c.document_id",
            "JOIN sources s ON s.id = d.source_id",
            "WHERE chunks_fts MATCH ?",
        ]
        params = [match_query, *params]
        if clauses:
            sql.append("AND " + " AND ".join(clauses))
        sql.append("ORDER BY rank LIMIT ?")
        params.append(limit)
        rows = self._conn.execute(" ".join(sql), params).fetchall()
        return [
            self._row_to_search_result(
                row, score=-float(row["rank"]), retrieval="fts"
            )
            for row in rows
        ]

    def search(
        self,
        query: str,
        *,
        version: str | None = None,
        loader: Loader | str | None = None,
        source_type: SourceType | str | None = None,
        verification: Verification | str | None = None,
        limit: int = 10,
        strict_filters: bool = False,
        hybrid: bool = False,
        query_vector: Sequence[float] | None = None,
        embedding_provider: str | None = None,
        embedding_model: str | None = None,
        vector_weight: float = 0.5,
        candidate_limit: int = 60,
    ) -> list[SearchResult]:
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            raise KnowledgeError("limit must be a positive integer")
        if not 0.0 <= float(vector_weight) <= 1.0:
            raise KnowledgeError("vector_weight must be between 0 and 1")
        if (
            not isinstance(candidate_limit, int)
            or isinstance(candidate_limit, bool)
            or candidate_limit <= 0
        ):
            raise KnowledgeError("candidate_limit must be a positive integer")

        analysis = analyze_query(query)
        if (
            hybrid
            and query_vector is not None
            and embedding_provider
            and embedding_model
        ):
            return self._search_hybrid(
                query,
                analysis=analysis,
                query_vector=query_vector,
                embedding_provider=embedding_provider,
                embedding_model=embedding_model,
                version=version,
                loader=loader,
                source_type=source_type,
                verification=verification,
                limit=limit,
                strict_filters=strict_filters,
                vector_weight=vector_weight,
                candidate_limit=candidate_limit,
            )
        candidates = self._search_fts(
            query,
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            limit=max(candidate_limit, limit),
            strict_filters=strict_filters,
            analysis=analysis,
        )
        return rank_results(
            analysis,
            normalize_scores(candidates),
            limit=limit,
        )

    def _search_hybrid(
        self,
        query: str,
        *,
        analysis: QueryAnalysis,
        query_vector: Sequence[float],
        embedding_provider: str,
        embedding_model: str,
        version: str | None,
        loader: Loader | str | None,
        source_type: SourceType | str | None,
        verification: Verification | str | None,
        limit: int,
        strict_filters: bool,
        vector_weight: float,
        candidate_limit: int,
    ) -> list[SearchResult]:
        candidate_limit = max(candidate_limit, limit)
        try:
            fts_results = self._search_fts(
                query,
                version=version,
                loader=loader,
                source_type=source_type,
                verification=verification,
                limit=candidate_limit,
                strict_filters=strict_filters,
                analysis=analysis,
            )
        except KnowledgeError:
            fts_results = []

        rows = self.load_embeddings(
            provider=embedding_provider,
            model=embedding_model,
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            strict_filters=strict_filters,
        )
        scored: list[tuple[float, sqlite3.Row]] = []
        for row in rows:
            vector = deserialize_vector(row["vector"], int(row["dimensions"]))
            similarity = cosine_similarity(query_vector, vector)
            if similarity > 0.0:
                scored.append((similarity, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        scored = scored[:candidate_limit]

        if not scored:
            return rank_results(
                analysis,
                normalize_scores(fts_results),
                limit=limit,
            )

        fts_by_id = {result.chunk_id: result for result in fts_results}
        vector_by_id = {
            int(row["chunk_id"]): (similarity, row) for similarity, row in scored
        }
        max_fts = max((result.score for result in fts_results), default=0.0)

        merged: list[SearchResult] = []
        for chunk_id in set(fts_by_id) | set(vector_by_id):
            if chunk_id in fts_by_id:
                base = fts_by_id[chunk_id]
                fts_score = base.score / max_fts if max_fts > 0.0 else 0.0
            else:
                similarity, row = vector_by_id[chunk_id]
                base = self._row_to_search_result(
                    row, score=similarity, retrieval="hybrid"
                )
                fts_score = 0.0
            vector_score = max(0.0, vector_by_id.get(chunk_id, (0.0, None))[0])
            combined = (1.0 - vector_weight) * fts_score + vector_weight * vector_score
            merged.append(replace(base, score=combined, retrieval="hybrid"))

        return rank_results(analysis, merged, limit=limit)

    def chunks_for_embedding(
        self,
        *,
        provider: str,
        model: str,
        refresh: bool = False,
        limit: int | None = None,
    ) -> list[tuple[int, str]]:
        if not provider or not model:
            raise KnowledgeError("provider and model are required for embeddings")
        if limit is not None and (
            not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0
        ):
            raise KnowledgeError("limit must be a positive integer")
        if refresh:
            sql = "SELECT c.id AS chunk_id, c.text FROM chunks c ORDER BY c.id"
            params: list[Any] = []
        else:
            sql = (
                "SELECT c.id AS chunk_id, c.text FROM chunks c "
                "LEFT JOIN chunk_embeddings e ON e.chunk_id = c.id "
                "AND e.provider = ? AND e.model = ? "
                "WHERE e.chunk_id IS NULL ORDER BY c.id"
            )
            params = [provider, model]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [(int(row["chunk_id"]), row["text"]) for row in rows]

    def store_embeddings(
        self,
        items: Sequence[tuple[int, Sequence[float]]],
        *,
        provider: str,
        model: str,
        dimensions: int,
    ) -> int:
        if not provider or not model:
            raise KnowledgeError("provider and model are required for embeddings")
        if not isinstance(dimensions, int) or isinstance(dimensions, bool) or dimensions <= 0:
            raise KnowledgeError("dimensions must be a positive integer")
        now = isoformat_z(utc_now())
        with self._conn:
            for chunk_id, vector in items:
                if len(vector) != dimensions:
                    raise KnowledgeError(
                        f"vector for chunk {chunk_id} has {len(vector)} dimensions, "
                        f"expected {dimensions}"
                    )
                self._conn.execute(
                    """
                    INSERT INTO chunk_embeddings
                        (chunk_id, provider, model, dimensions, vector, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id, provider, model) DO UPDATE SET
                        dimensions = excluded.dimensions,
                        vector = excluded.vector,
                        created_at = excluded.created_at
                    """,
                    (
                        chunk_id,
                        provider,
                        model,
                        dimensions,
                        serialize_vector(vector),
                        now,
                    ),
                )
        return len(items)

    def embedding_count(
        self, provider: str | None = None, model: str | None = None
    ) -> int:
        sql = "SELECT COUNT(*) FROM chunk_embeddings WHERE 1 = 1"
        params: list[Any] = []
        if provider:
            sql += " AND provider = ?"
            params.append(provider)
        if model:
            sql += " AND model = ?"
            params.append(model)
        return int(self._conn.execute(sql, params).fetchone()[0])

    def embedding_stats(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT provider, model, COUNT(*) AS count FROM chunk_embeddings "
            "GROUP BY provider, model ORDER BY count DESC"
        ).fetchall()
        return {
            f"{row['provider']}:{row['model']}": int(row["count"]) for row in rows
        }

    def load_embeddings(
        self,
        *,
        provider: str,
        model: str,
        version: str | None = None,
        loader: Loader | str | None = None,
        source_type: SourceType | str | None = None,
        verification: Verification | str | None = None,
        strict_filters: bool = False,
    ) -> list[sqlite3.Row]:
        clauses, params = self._filter_clauses(
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            strict_filters=strict_filters,
        )
        sql = [
            "SELECT c.id AS chunk_id, c.text, e.vector, e.dimensions,",
            "s.id AS source_id, s.title, s.url, s.publisher, s.source_type,",
            "s.minecraft_version, s.loader, s.verification, s.retrieved_at",
            "FROM chunk_embeddings e",
            "JOIN chunks c ON c.id = e.chunk_id",
            "JOIN documents d ON d.id = c.document_id",
            "JOIN sources s ON s.id = d.source_id",
            "WHERE e.provider = ? AND e.model = ?",
        ]
        params = [provider, model, *params]
        if clauses:
            sql.append("AND " + " AND ".join(clauses))
        sql.append("ORDER BY c.id")
        return self._conn.execute(" ".join(sql), params).fetchall()

    def stats(self) -> dict[str, Any]:
        def count(sql: str, params: Sequence[Any] = ()) -> int:
            return int(self._conn.execute(sql, params).fetchone()[0])

        def grouped(column: str) -> dict[str, int]:
            rows = self._conn.execute(
                f"SELECT {column} AS key, COUNT(*) AS count FROM sources "
                f"GROUP BY {column} ORDER BY count DESC"
            ).fetchall()
            return {str(row["key"]): int(row["count"]) for row in rows}

        return {
            "database_path": self.path,
            "schema_version": self.schema_version,
            "sources": count("SELECT COUNT(*) FROM sources"),
            "documents": count("SELECT COUNT(*) FROM documents"),
            "chunks": count("SELECT COUNT(*) FROM chunks"),
            "embeddings": self.embedding_count(),
            "embedding_providers": self.embedding_stats(),
            "by_source_type": grouped("source_type"),
            "by_version": grouped("minecraft_version"),
            "by_loader": grouped("loader"),
            "by_verification": grouped("verification"),
        }

    def list_sources(
        self,
        *,
        limit: int = 50,
        version: str | None = None,
        loader: Loader | str | None = None,
    ) -> list[SourceRecord]:
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            raise KnowledgeError("limit must be a positive integer")
        sql = [
            "SELECT s.*, COUNT(c.id) AS chunk_count",
            "FROM sources s",
            "LEFT JOIN documents d ON d.source_id = s.id",
            "LEFT JOIN chunks c ON c.document_id = d.id",
            "WHERE 1 = 1",
        ]
        params: list[Any] = []
        if version:
            info = normalize_version(version)
            sql.append("AND s.minecraft_version = ?")
            params.append(info.exact)
        if loader:
            sql.append("AND s.loader = ?")
            params.append(normalize_loader(loader).value)
        sql.append("GROUP BY s.id ORDER BY s.updated_at DESC, s.id DESC LIMIT ?")
        params.append(limit)
        rows = self._conn.execute(" ".join(sql), params).fetchall()
        return [self._row_to_source(row) for row in rows]

    def get_source(self, source_id: int) -> SourceRecord | None:
        row = self._conn.execute(
            "SELECT s.*, COUNT(c.id) AS chunk_count "
            "FROM sources s "
            "LEFT JOIN documents d ON d.source_id = s.id "
            "LEFT JOIN chunks c ON c.document_id = d.id "
            "WHERE s.id = ? GROUP BY s.id",
            (source_id,),
        ).fetchone()
        return self._row_to_source(row) if row is not None else None

    def delete_source(self, source_id: int) -> bool:
        with self._conn:
            doc = self._conn.execute(
                "SELECT id FROM documents WHERE source_id = ?", (source_id,)
            ).fetchone()
            if doc is not None:
                self._delete_chunks(int(doc["id"]))
            cursor = self._conn.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_source(row: sqlite3.Row) -> SourceRecord:
        try:
            metadata = json.loads(row["metadata_json"])
        except (TypeError, ValueError):
            metadata = {}
        return SourceRecord(
            id=int(row["id"]),
            url=row["url"],
            title=row["title"],
            source_type=SourceType(row["source_type"]),
            publisher=row["publisher"],
            minecraft_version=row["minecraft_version"],
            loader=Loader(row["loader"]),
            verification=Verification(row["verification"]),
            retrieved_at=row["retrieved_at"],
            updated_at=row["updated_at"],
            content_hash=row["content_hash"],
            chunk_count=int(row["chunk_count"]),
            metadata=metadata,
        )
