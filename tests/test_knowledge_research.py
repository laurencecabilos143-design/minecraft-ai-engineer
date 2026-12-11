"""Tests for research orchestration."""

from __future__ import annotations

from datetime import datetime, timezone

from mcai.errors import ConnectorError
from mcai.knowledge.connectors.base import Connector
from mcai.knowledge.models import (
    KnowledgeDocument,
    Loader,
    SourceSpec,
    SourceType,
    Verification,
)
from mcai.knowledge.research import BootstrapReport, ResearchService
from mcai.knowledge.store import KnowledgeStore

FIXED = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


def make_spec(url: str, source_type: SourceType = SourceType.WIKI) -> SourceSpec:
    return SourceSpec(
        url=url,
        source_type=source_type,
        title="Test Source",
        publisher="Test",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.COMMUNITY,
    )


def make_doc(spec: SourceSpec, content: str = "biome terrain " * 50) -> KnowledgeDocument:
    return KnowledgeDocument.from_spec(spec, content, retrieved_at=FIXED)


class FakeConnector(Connector):
    def __init__(self, documents=None, error=None, seen=None):
        self.documents = documents or []
        self.error = error
        self.seen = seen if seen is not None else []

    def fetch(self, spec: SourceSpec):
        self.seen.append(spec)
        if self.error:
            raise self.error
        return self.documents


def test_service_ingests_chunks_and_searches():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        connector = FakeConnector([make_doc(spec)])
        service = ResearchService(
            store,
            {SourceType.WIKI: connector},
            chunk_size=120,
            chunk_overlap=20,
        )
        report = service.ingest(spec)
        assert report.ok
        assert len(report.results) == 1
        assert report.results[0].chunks > 1
        results = service.search("biome", version="1.21.1")
        assert results
        assert results[0].url == spec.url
    finally:
        store.close()


def test_missing_connector_returns_error():
    store = KnowledgeStore(":memory:")
    try:
        service = ResearchService(store, {})
        report = service.ingest(make_spec("https://example.com/a"))
        assert not report.ok
        assert "no connector registered" in report.error
    finally:
        store.close()


def test_connector_error_is_captured():
    store = KnowledgeStore(":memory:")
    try:
        connector = FakeConnector(error=ConnectorError("network down"))
        service = ResearchService(store, {SourceType.WIKI: connector})
        report = service.ingest(make_spec("https://example.com/a"))
        assert not report.ok
        assert "network down" in report.error
        assert store.stats()["sources"] == 0
    finally:
        store.close()


def test_empty_documents_is_error():
    store = KnowledgeStore(":memory:")
    try:
        service = ResearchService(store, {SourceType.WIKI: FakeConnector([])})
        report = service.ingest(make_spec("https://example.com/a"))
        assert not report.ok
        assert "no documents" in report.error
    finally:
        store.close()


def test_ingest_many_counts_success_and_failure():
    store = KnowledgeStore(":memory:")
    try:
        good_spec = make_spec("https://example.com/good")
        bad_spec = make_spec("https://example.com/bad")
        good = FakeConnector([make_doc(good_spec)])
        bad = FakeConnector(error=ConnectorError("bad source"))
        service = ResearchService(store, {SourceType.WIKI: good})
        # Route the failing spec through a second service to simulate a mixed batch.
        good_report = service.ingest(good_spec)
        bad_report = ResearchService(store, {SourceType.WIKI: bad}).ingest(bad_spec)
        batch = BootstrapReport((good_report, bad_report))
        assert batch.success_count == 1
        assert batch.failure_count == 1
        assert batch.document_count == 1
        assert batch.chunk_count == good_report.results[0].chunks
        assert batch.to_dict()["failure_count"] == 1
    finally:
        store.close()


def test_refresh_flag_propagates_to_connector():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        seen = []
        connector = FakeConnector([make_doc(spec)], seen=seen)
        service = ResearchService(store, {SourceType.WIKI: connector})
        service.ingest_many([spec], refresh=True)
        assert seen[0].metadata["refresh"] is True
    finally:
        store.close()


def test_stats_and_sources_delegate():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        service = ResearchService(
            store, {SourceType.WIKI: FakeConnector([make_doc(spec)])}
        )
        service.ingest(spec)
        assert service.stats()["sources"] == 1
        assert len(service.sources()) == 1
    finally:
        store.close()
