"""Orchestrate source fetching, chunking, storage, and retrieval."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Mapping

from mcai.knowledge.chunking import chunk_text
from mcai.knowledge.models import (
    IngestResult,
    Loader,
    SearchResult,
    SourceRecord,
    SourceSpec,
    SourceType,
    Verification,
)
from mcai.knowledge.store import KnowledgeStore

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
        logger=None,
    ) -> None:
        self.store = store
        self.connectors = dict(connectors)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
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
        return self.store.search(
            query,
            version=version,
            loader=loader,
            source_type=source_type,
            verification=verification,
            limit=limit,
            strict_filters=strict_filters,
        )

    def stats(self) -> dict:
        return self.store.stats()

    def sources(
        self,
        *,
        limit: int = 50,
        version: str | None = None,
        loader: Loader | str | None = None,
    ) -> list[SourceRecord]:
        return self.store.list_sources(limit=limit, version=version, loader=loader)
