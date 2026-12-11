"""Orchestrate source fetching, chunking, storage, and retrieval."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Mapping

from mcai.errors import EmbeddingError, KnowledgeError
from mcai.knowledge.answer import AnswerComposer, ResearchAnswer
from mcai.knowledge.chunking import chunk_text
from mcai.knowledge.embeddings import EmbeddingProvider
from mcai.knowledge.models import (
    IngestResult,
    Loader,
    SearchResult,
    SourceRecord,
    SourceSpec,
    SourceType,
    Verification,
)
from mcai.knowledge.query import analyze_query
from mcai.knowledge.store import KnowledgeStore
from mcai.llm.base import LLMProvider
from mcai.llm.grounded import GroundedAnswer, GroundedAnswerGenerator

from .connectors.base import Connector


@dataclass(frozen=True)
class IngestReport:
    spec: SourceSpec
    results: tuple[IngestResult, ...]
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.results)

    def to_dict(self) -> dict:
        return {
            "url": self.spec.url,
            "title": self.spec.title,
            "source_type": self.spec.source_type.value,
            "minecraft_version": self.spec.minecraft_version,
            "loader": self.spec.loader.value,
            "verification": self.spec.verification.value,
            "ok": self.ok,
            "error": self.error,
            "results": [result.to_dict() for result in self.results],
        }


@dataclass(frozen=True)
class BootstrapReport:
    reports: tuple[IngestReport, ...]

    @property
    def success_count(self) -> int:
        return sum(1 for report in self.reports if report.ok)

    @property
    def failure_count(self) -> int:
        return sum(1 for report in self.reports if not report.ok)

    @property
    def document_count(self) -> int:
        return sum(len(report.results) for report in self.reports)

    @property
    def chunk_count(self) -> int:
        return sum(result.chunks for report in self.reports for result in report.results)

    def to_dict(self) -> dict:
        return {
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "document_count": self.document_count,
            "chunk_count": self.chunk_count,
            "reports": [report.to_dict() for report in self.reports],
        }


class ResearchService:
    """Coordinates connectors and the knowledge store."""

    def __init__(
        self,
        store: KnowledgeStore,
        connectors: Mapping[SourceType, Connector],
        *,
        chunk_size: int = 1200,
        chunk_overlap: int = 200,
        embedding_provider: EmbeddingProvider | None = None,
        embedding_batch_size: int = 32,
        vector_weight: float = 0.5,
        candidate_limit: int = 60,
        llm_provider: LLMProvider | None = None,
        llm_error: str | None = None,
        llm_max_sources: int = 8,
        llm_max_source_chars: int = 4000,
        llm_max_tokens: int = 1200,
        llm_temperature: float = 0.2,
        logger=None,
    ) -> None:
        self.store = store
        self.connectors = dict(connectors)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.embedding_provider = embedding_provider
        self.embedding_batch_size = embedding_batch_size
        self.vector_weight = vector_weight
        self.candidate_limit = candidate_limit
        self.llm_provider = llm_provider
        self.llm_error = llm_error
        self.llm_max_sources = llm_max_sources
        self.llm_max_source_chars = llm_max_source_chars
        self.llm_max_tokens = llm_max_tokens
        self.llm_temperature = llm_temperature
        self.answer_composer = AnswerComposer()
        self.logger = logger

    def ingest(self, spec: SourceSpec) -> IngestReport:
        connector = self.connectors.get(spec.source_type)
        if connector is None:
            return IngestReport(
                spec,
                (),
                f"no connector registered for {spec.source_type.value}",
            )
        try:
            documents = connector.fetch(spec)
            if not documents:
                return IngestReport(spec, (), "connector returned no documents")
            results = []
            for document in documents:
                chunks = chunk_text(
                    document.content,
                    chunk_size=self.chunk_size,
                    overlap=self.chunk_overlap,
                )
                results.append(self.store.ingest(document, chunks))
            return IngestReport(spec, tuple(results))
        except Exception as exc:  # one failed source must not abort a batch
            if self.logger is not None:
                self.logger.error(
                    "knowledge_ingest_failed",
                    extra={
                        "source_url": spec.url,
                        "source_type": spec.source_type.value,
                        "error": str(exc),
                    },
                )
            return IngestReport(spec, (), str(exc))

    def ingest_many(
        self,
        specs: Iterable[SourceSpec],
        *,
        refresh: bool = False,
    ) -> BootstrapReport:
        reports = []
        for spec in specs:
            if refresh:
                spec = replace(
                    spec,
                    metadata={**spec.metadata, "refresh": True},
                )
            reports.append(self.ingest(spec))
        return BootstrapReport(tuple(reports))

    def embedding_ready(self) -> bool:
        if self.embedding_provider is None:
            return False
        return (
            self.store.embedding_count(
                self.embedding_provider.name, self.embedding_provider.model
            )
            > 0
        )

    def embedding_info(self) -> dict:
        provider = self.embedding_provider
        return {
            "configured": provider is not None,
            "provider": provider.name if provider else None,
            "model": provider.model if provider else None,
            "dimensions": provider.dimensions if provider else None,
            "vectors": (
                self.store.embedding_count(provider.name, provider.model)
                if provider
                else 0
            ),
            "ready": self.embedding_ready(),
        }

    def embed_missing(self, *, refresh: bool = False, limit: int | None = None) -> int:
        provider = self.embedding_provider
        if provider is None:
            raise KnowledgeError("embeddings are disabled in configuration")
        total = 0
        if refresh:
            chunks = self.store.chunks_for_embedding(
                provider=provider.name,
                model=provider.model,
                refresh=True,
                limit=limit,
            )
            for start in range(0, len(chunks), self.embedding_batch_size):
                batch = chunks[start : start + self.embedding_batch_size]
                vectors = provider.embed([text for _, text in batch])
                if len(vectors) != len(batch):
                    raise EmbeddingError(
                        "embedding provider returned the wrong number of vectors"
                    )
                total += self.store.store_embeddings(
                    list(zip((chunk_id for chunk_id, _ in batch), vectors)),
                    provider=provider.name,
                    model=provider.model,
                    dimensions=provider.dimensions,
                )
            return total

        while True:
            remaining = None if limit is None else limit - total
            if remaining is not None and remaining <= 0:
                break
            batch_limit = self.embedding_batch_size
            if remaining is not None:
                batch_limit = min(batch_limit, remaining)
            chunks = self.store.chunks_for_embedding(
                provider=provider.name,
                model=provider.model,
                limit=batch_limit,
            )
            if not chunks:
                break
            vectors = provider.embed([text for _, text in chunks])
            if len(vectors) != len(chunks):
                raise EmbeddingError(
                    "embedding provider returned the wrong number of vectors"
                )
            total += self.store.store_embeddings(
                list(zip((chunk_id for chunk_id, _ in chunks), vectors)),
                provider=provider.name,
                model=provider.model,
                dimensions=provider.dimensions,
            )
        if self.logger is not None and total:
            self.logger.info(
                "knowledge_embeddings_stored",
                extra={
                    "provider": provider.name,
                    "model": provider.model,
                    "vectors": total,
                },
            )
        return total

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
    ) -> list[SearchResult]:
        if hybrid and self.embedding_ready():
            provider = self.embedding_provider
            try:
                query_vector = provider.embed([analyze_query(query).embedding_text])[0]
                return self.store.search(
                    query,
                    version=version,
                    loader=loader,
                    source_type=source_type,
                    verification=verification,
                    limit=limit,
                    strict_filters=strict_filters,
                    hybrid=True,
                    query_vector=query_vector,
                    embedding_provider=provider.name,
                    embedding_model=provider.model,
                    vector_weight=self.vector_weight,
                    candidate_limit=self.candidate_limit,
                )
            except EmbeddingError as exc:
                if self.logger is not None:
                    self.logger.warning(
                        "knowledge_hybrid_search_failed",
                        extra={"error": str(exc)},
                    )
        return self.store.search(
            query,
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            limit=limit,
            strict_filters=strict_filters,
        )

    def research(
        self,
        question: str,
        *,
        minecraft_version: str,
        loader: Loader | str,
        limit: int = 10,
        strict: bool = False,
        verified_only: bool = False,
        hybrid: bool = True,
        max_findings: int = 10,
    ) -> ResearchAnswer:
        warnings: list[str] = []
        mode = "fts"
        results: list[SearchResult] = []
        verification = Verification.VERIFIED if verified_only else None

        if hybrid and self.embedding_ready():
            provider = self.embedding_provider
            try:
                query_vector = provider.embed([analyze_query(question).embedding_text])[0]
                results = self.store.search(
                    question,
                    version=minecraft_version,
                    loader=loader,
                    verification=verification,
                    limit=limit,
                    strict_filters=strict,
                    hybrid=True,
                    query_vector=query_vector,
                    embedding_provider=provider.name,
                    embedding_model=provider.model,
                    vector_weight=self.vector_weight,
                    candidate_limit=self.candidate_limit,
                )
                mode = f"hybrid ({provider.name}:{provider.model})"
            except EmbeddingError as exc:
                warnings.append(
                    "Hybrid retrieval failed; the answer uses FTS only. "
                    f"Provider error: {exc}"
                )
                results = self.store.search(
                    question,
                    version=minecraft_version,
                    loader=loader,
                    verification=verification,
                    limit=limit,
                    strict_filters=strict,
                )
        else:
            if hybrid:
                warnings.append(
                    "Embeddings are not built for the configured provider; the "
                    "answer uses FTS only. Run `mcai knowledge embed` to enable "
                    "hybrid retrieval."
                )
            results = self.store.search(
                question,
                version=minecraft_version,
                loader=loader,
                verification=verification,
                limit=limit,
                strict_filters=strict,
            )

        return self.answer_composer.compose(
            question,
            results,
            minecraft_version=minecraft_version,
            loader=loader,
            mode=mode,
            strict=strict,
            verified_only=verified_only,
            max_findings=max_findings,
            extra_warnings=warnings,
        )

    def ask(
        self,
        question: str,
        *,
        minecraft_version: str,
        loader: Loader | str,
        limit: int = 10,
        strict: bool = False,
        verified_only: bool = False,
        hybrid: bool = True,
        max_findings: int = 10,
        use_llm: bool = True,
    ) -> GroundedAnswer:
        """Retrieve first, then generate a grounded answer or extractive fallback."""
        extractive = self.research(
            question,
            minecraft_version=minecraft_version,
            loader=loader,
            limit=limit,
            strict=strict,
            verified_only=verified_only,
            hybrid=hybrid,
            max_findings=max_findings,
        )
        generator = GroundedAnswerGenerator(
            self.llm_provider,
            max_sources=self.llm_max_sources,
            max_source_chars=self.llm_max_source_chars,
            max_tokens=self.llm_max_tokens,
            temperature=self.llm_temperature,
        )
        return generator.generate(
            question,
            extractive,
            requested_version=minecraft_version,
            requested_loader=loader,
            use_llm=use_llm,
            fallback_reason=self.llm_error if use_llm else None,
        )

    def stats(self) -> dict:
        stats = self.store.stats()
        stats["embedding_config"] = self.embedding_info()
        return stats

    def sources(
        self,
        *,
        limit: int = 50,
        version: str | None = None,
        loader: Loader | str | None = None,
    ) -> list[SourceRecord]:
        return self.store.list_sources(limit=limit, version=version, loader=loader)
