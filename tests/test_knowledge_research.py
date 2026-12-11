"""Tests for research orchestration."""

from __future__ import annotations

from datetime import datetime, timezone

from mcai.errors import ConnectorError, EmbeddingError, KnowledgeError
from mcai.knowledge.connectors.base import Connector
from mcai.knowledge.embeddings import LocalHashEmbeddingProvider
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


def test_embed_missing_and_hybrid_research():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        connector = FakeConnector(
            [make_doc(spec, "Biome modifiers add placed features to biomes. "
                            "Use a biome modifier to add features.")]
        )
        service = ResearchService(
            store,
            {SourceType.WIKI: connector},
            embedding_provider=LocalHashEmbeddingProvider(dimensions=64),
        )
        service.ingest(spec)
        assert service.embedding_ready() is False
        assert service.embed_missing() > 0
        assert service.embedding_ready() is True
        results = service.search("biome features", hybrid=True)
        assert results
        answer = service.research(
            "How do I add features to a biome?",
            minecraft_version="1.21.1",
            loader="neoforge",
        )
        assert answer.mode.startswith("hybrid")
        assert answer.citations
        assert answer.citations[0].url == spec.url
        assert answer.citations[0].verification is Verification.COMMUNITY
    finally:
        store.close()


def test_research_falls_back_without_embeddings():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        service = ResearchService(
            store,
            {SourceType.WIKI: FakeConnector([make_doc(spec)])},
            embedding_provider=LocalHashEmbeddingProvider(dimensions=64),
        )
        service.ingest(spec)
        answer = service.research(
            "How do I add features to a biome?",
            minecraft_version="1.21.1",
            loader="neoforge",
        )
        assert answer.mode == "fts"
        assert any("Embeddings are not built" in warning for warning in answer.warnings)
        assert answer.citations
    finally:
        store.close()


def test_embed_missing_requires_provider():
    store = KnowledgeStore(":memory:")
    try:
        service = ResearchService(store, {})
        try:
            service.embed_missing()
        except KnowledgeError as exc:
            assert "disabled" in str(exc)
        else:
            raise AssertionError("expected KnowledgeError")
    finally:
        store.close()


def test_embedding_info_and_refresh():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        service = ResearchService(
            store,
            {SourceType.WIKI: FakeConnector([make_doc(spec)])},
            embedding_provider=LocalHashEmbeddingProvider(dimensions=64),
        )
        service.ingest(spec)
        first = service.embed_missing()
        assert first > 0
        info = service.embedding_info()
        assert info["configured"] is True
        assert info["ready"] is True
        assert info["vectors"] == first
        assert service.embed_missing() == 0
        assert service.embed_missing(refresh=True) == first
    finally:
        store.close()


class _FailingProvider:
    name = "fail"
    model = "fail-v1"
    dimensions = 8

    def embed(self, texts):
        raise EmbeddingError("provider down")


def test_hybrid_provider_failure_falls_back_to_fts():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        service = ResearchService(
            store,
            {SourceType.WIKI: FakeConnector([make_doc(spec)])},
            embedding_provider=_FailingProvider(),
        )
        service.ingest(spec)
        chunk_id = store.chunks_for_embedding(provider="fail", model="fail-v1")[0][0]
        store.store_embeddings(
            [(chunk_id, [0.0] * 8)],
            provider="fail",
            model="fail-v1",
            dimensions=8,
        )
        results = service.search("biome", hybrid=True)
        assert results
        answer = service.research(
            "How do I add features to a biome?",
            minecraft_version="1.21.1",
            loader="neoforge",
        )
        assert answer.mode == "fts"
        assert any("Hybrid retrieval failed" in warning for warning in answer.warnings)
    finally:
        store.close()


def test_research_verified_only_can_be_insufficient():
    store = KnowledgeStore(":memory:")
    try:
        spec = make_spec("https://example.com/a")
        doc = KnowledgeDocument.from_spec(
            SourceSpec(
                url=spec.url,
                source_type=SourceType.YOUTUBE,
                title="Tutorial",
                minecraft_version="1.21.1",
                loader=Loader.NEOFORGE,
                verification=Verification.UNVERIFIED,
            ),
            "Custom biome tutorials add features to biomes.",
            retrieved_at=FIXED,
        )
        service = ResearchService(store, {SourceType.WIKI: FakeConnector([doc])})
        answer = service.research(
            "How do I add features to a biome?",
            minecraft_version="1.21.1",
            loader="neoforge",
            verified_only=True,
        )
        assert answer.citations == ()
        assert "do not have enough stored" in answer.answer
    finally:
        store.close()


def test_research_limit_is_respected():
    store = KnowledgeStore(":memory:")
    try:
        for index in range(3):
            spec = make_spec(f"https://example.com/{index}")
            doc = KnowledgeDocument.from_spec(
                spec,
                f"Biome modifier reference number {index} adds features to biomes.",
                retrieved_at=FIXED,
            )
            store.ingest(doc, [doc.content])
        service = ResearchService(store, {})
        answer = service.research(
            "How do I add features to a biome?",
            minecraft_version="1.21.1",
            loader="neoforge",
            limit=1,
        )
        assert len(answer.results) == 1
        assert len(answer.citations) == 1
    finally:
        store.close()
