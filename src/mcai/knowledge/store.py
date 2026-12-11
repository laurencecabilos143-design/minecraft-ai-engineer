"""SQLite-backed, version-aware knowledge storage with FTS5 search."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Sequence

from mcai.errors import KnowledgeError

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

SCHEMA_VERSION = 1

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
"""


def build_match_query(query: str) -> str:
    """Build a safe FTS5 OR-query from free text."""
    tokens = re.findall(r"[A-Za-z0-9_]+", query or "")
    if not tokens:
        raise KnowledgeError("query must contain at least one word")
    return " OR ".join(f'"{token}"' for token in tokens)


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
    ) -> list[SearchResult]:
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            raise KnowledgeError("limit must be a positive integer")

        match_query = build_match_query(query)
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
        params: list[Any] = [match_query]

        if version:
            info = normalize_version(version)
            if strict_filters:
                sql.append("AND s.minecraft_version = ?")
                params.append(info.exact)
            else:
                sql.append(
                    "AND (s.minecraft_version = ? OR s.version_family = ? "
                    "OR s.minecraft_version = 'general')"
                )
                params.extend([info.exact, info.family])
        if loader:
            loader_value = normalize_loader(loader).value
            if strict_filters:
                sql.append("AND s.loader = ?")
                params.append(loader_value)
            else:
                sql.append("AND (s.loader = ? OR s.loader = 'general')")
                params.append(loader_value)
        if source_type:
            sql.append("AND s.source_type = ?")
            params.append(normalize_source_type(source_type).value)
        if verification:
            sql.append("AND s.verification = ?")
            params.append(normalize_verification(verification).value)

        sql.append("ORDER BY rank LIMIT ?")
        params.append(limit)

        rows = self._conn.execute(" ".join(sql), params).fetchall()
        return [
            SearchResult(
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
                score=-float(row["rank"]),
            )
            for row in rows
        ]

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
