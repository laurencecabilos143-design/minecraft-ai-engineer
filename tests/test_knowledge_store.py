"""Tests for the SQLite FTS5 knowledge store."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from mcai.errors import KnowledgeError
from mcai.knowledge.chunking import chunk_text
from mcai.knowledge.models import (
    KnowledgeDocument,
    Loader,
    SourceSpec,
    SourceType,
    Verification,
)
from mcai.knowledge.store import KnowledgeStore, build_match_query

FIXED = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


@pytest.fixture()
def store():
    db = KnowledgeStore(":memory:")
    yield db
    db.close()


def make_doc(
    url: str,
    content: str,
    *,
    title: str = "Doc",
    version: str = "1.21.1",
    loader: Loader = Loader.NEOFORGE,
    verification: Verification = Verification.VERIFIED,
    source_type: SourceType = SourceType.OFFICIAL_DOCS,
    retrieved_at: datetime = FIXED,
    metadata: dict | None = None,
) -> KnowledgeDocument:
    spec = SourceSpec(
        url=url,
        source_type=source_type,
        title=title,
        publisher="Publisher",
        minecraft_version=version,
        loader=loader,
        verification=verification,
        metadata=metadata or {},
    )
    return KnowledgeDocument.from_spec(spec, content, retrieved_at=retrieved_at)


def ingest(store: KnowledgeStore, doc: KnowledgeDocument):
    return store.ingest(doc, chunk_text(doc.content, chunk_size=120, overlap=20))


def test_ingest_and_stats(store):
    result = ingest(store, make_doc("https://example.com/a", "biome terrain " * 80))
    assert result.status == "created"
    assert result.chunks > 1

    stats = store.stats()
    assert stats["sources"] == 1
    assert stats["documents"] == 1
    assert stats["chunks"] == result.chunks
    assert stats["by_version"] == {"1.21.1": 1}
    assert stats["by_loader"] == {"neoforge": 1}
    assert stats["by_verification"] == {"verified": 1}
    assert stats["schema_version"] == 2


def test_same_content_is_unchanged_and_updates_retrieval_time(store):
    doc = make_doc("https://example.com/a", "biome terrain")
    first = ingest(store, doc)
    later = datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc)
    second = ingest(
        store,
        make_doc("https://example.com/a", "biome terrain", retrieved_at=later),
    )
    assert first.status == "created"
    assert second.status == "unchanged"
    assert second.chunks == first.chunks
    assert store.stats()["sources"] == 1
    assert store.get_source(first.source_id).retrieved_at == "2026-12-12T07:00:00Z"


def test_search_includes_vanilla_baseline_for_loader_queries(store):
    ingest(
        store,
        make_doc(
            "https://minecraft.wiki/w/Biome_definition",
            "Biome definition climate temperature effects has_precipitation.",
            title="Biome definition",
            version="general",
            loader=Loader.VANILLA,
            verification=Verification.COMMUNITY,
            source_type=SourceType.WIKI,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://docs.minecraftforge.net/en/1.20.x/registries/",
            "Forge registry registration DeferredRegister.",
            title="Registries",
            version="1.20.x",
            loader=Loader.FORGE,
        ),
    )
    biome_results = store.search(
        "biome", version="1.20.1", loader=Loader.FORGE
    )
    registry_results = store.search(
        "registry", version="1.20.1", loader=Loader.FORGE
    )
    assert Loader.VANILLA in {result.loader for result in biome_results}
    assert Loader.FORGE in {result.loader for result in registry_results}


def test_same_content_can_update_title(store):
    first = ingest(store, make_doc("https://example.com/a", "biome terrain", title="Old"))
    ingest(store, make_doc("https://example.com/a", "biome terrain", title="New"))
    assert store.get_source(first.source_id).title == "New"


def test_changed_content_replaces_old_chunks(store):
    first = ingest(store, make_doc("https://example.com/a", "alpha terrain"))
    assert store.search("alpha")
    second = ingest(store, make_doc("https://example.com/a", "beta terrain"))
    assert second.status == "updated"
    assert second.chunks != 0
    assert store.search("alpha") == []
    assert store.search("beta")
    assert store.stats()["sources"] == 1


def test_version_family_and_loader_separation(store):
    ingest(
        store,
        make_doc(
            "https://example.com/forge",
            "sharedterm forge biome",
            version="1.20.1",
            loader=Loader.FORGE,
            source_type=SourceType.OFFICIAL_DOCS,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/neo",
            "sharedterm neoforge biome",
            version="1.21.1",
            loader=Loader.NEOFORGE,
            source_type=SourceType.OFFICIAL_DOCS,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/java",
            "sharedterm java biome",
            version="general",
            loader=Loader.JAVA,
            source_type=SourceType.JAVA_DOCS,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/general",
            "sharedterm general biome",
            version="general",
            loader=Loader.GENERAL,
            source_type=SourceType.FILE,
        ),
    )

    versions = {result.minecraft_version for result in store.search("sharedterm", version="1.21.1")}
    assert versions == {"1.21.1", "general"}

    strict_versions = {
        result.minecraft_version
        for result in store.search("sharedterm", version="1.21.1", strict_filters=True)
    }
    assert strict_versions == {"1.21.1"}

    loaders = {result.loader for result in store.search("sharedterm", loader="neoforge")}
    assert loaders == {Loader.NEOFORGE, Loader.GENERAL}

    strict_loaders = {
        result.loader
        for result in store.search("sharedterm", loader="neoforge", strict_filters=True)
    }
    assert strict_loaders == {Loader.NEOFORGE}


def test_source_type_and_verification_filters(store):
    ingest(
        store,
        make_doc(
            "https://example.com/wiki",
            "sharedterm wiki biome",
            source_type=SourceType.WIKI,
            verification=Verification.COMMUNITY,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/video",
            "sharedterm video biome",
            source_type=SourceType.YOUTUBE,
            verification=Verification.UNVERIFIED,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/docs",
            "sharedterm docs biome",
            source_type=SourceType.OFFICIAL_DOCS,
            verification=Verification.VERIFIED,
        ),
    )

    types = {result.source_type for result in store.search("sharedterm", source_type="wiki")}
    assert types == {SourceType.WIKI}

    verifications = {
        result.verification
        for result in store.search("sharedterm", verification="unverified")
    }
    assert verifications == {Verification.UNVERIFIED}


def test_list_sources_filters_and_chunk_counts(store):
    ingest(store, make_doc("https://example.com/a", "biome terrain", version="1.21.1"))
    ingest(
        store,
        make_doc(
            "https://example.com/b",
            "biome terrain",
            version="1.20.1",
            loader=Loader.FORGE,
        ),
    )
    assert len(store.list_sources()) == 2
    assert len(store.list_sources(version="1.21.1")) == 1
    assert len(store.list_sources(loader="forge")) == 1
    assert store.list_sources(version="1.21.1")[0].chunk_count > 0


def test_delete_source_removes_chunks_and_search(store):
    result = ingest(store, make_doc("https://example.com/a", "alpha terrain"))
    assert store.search("alpha")
    assert store.delete_source(result.source_id) is True
    assert store.search("alpha") == []
    assert store.get_source(result.source_id) is None
    assert store.stats()["sources"] == 0
    assert store.stats()["chunks"] == 0
    assert store.delete_source(result.source_id) is False


def test_metadata_roundtrip(store):
    result = ingest(
        store,
        make_doc(
            "https://example.com/a",
            "biome terrain",
            metadata={"topics": ["biome"], "channel": "Example"},
        ),
    )
    record = store.get_source(result.source_id)
    assert record.metadata["topics"] == ["biome"]
    assert record.metadata["channel"] == "Example"


def test_build_match_query_escapes_fts_syntax():
    query = build_match_query('biome OR ( "terrain')
    assert query == '"biome" OR "OR" OR "terrain"'
    assert build_match_query("custom biome") == '"custom" OR "biome"'
    with pytest.raises(KnowledgeError):
        build_match_query("!!!")
    with pytest.raises(KnowledgeError):
        build_match_query("")


def test_search_handles_fts_operator_characters(store):
    ingest(store, make_doc("https://example.com/a", "biome terrain"))
    assert store.search("biome OR (")  # must not raise an FTS syntax error


def test_invalid_limit_raises(store):
    with pytest.raises(KnowledgeError):
        store.search("biome", limit=0)
    with pytest.raises(KnowledgeError):
        store.list_sources(limit=0)


def test_version_family_matches_patch_queries(store):
    ingest(
        store,
        make_doc(
            "https://example.com/family",
            "familyterm biome",
            version="1.21.x",
            loader=Loader.NEOFORGE,
        ),
    )
    assert store.search("familyterm", version="1.21.1")
    assert store.search("familyterm", version="1.21.1", strict_filters=True) == []


def test_same_url_different_versions_are_separate_sources(store):
    ingest(store, make_doc("https://example.com/page", "alpha biome", version="1.20.1", loader=Loader.FORGE))
    ingest(store, make_doc("https://example.com/page", "beta biome", version="1.21.1", loader=Loader.NEOFORGE))
    assert store.stats()["sources"] == 2
    assert len(store.list_sources(version="1.20.1")) == 1
    assert len(store.list_sources(version="1.21.1")) == 1


def test_schema_migrates_v1_database(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()
    store = KnowledgeStore(path)
    try:
        assert store.schema_version == 2
        row = store.connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name = 'chunk_embeddings'"
        ).fetchone()
        assert row is not None
    finally:
        store.close()


def test_embedding_storage_count_and_stats(store):
    ingest(store, make_doc("https://example.com/a", "alpha biome"))
    chunks = store.chunks_for_embedding(provider="test", model="test-v1")
    assert chunks
    stored = store.store_embeddings(
        [(chunk_id, [1.0, 0.0]) for chunk_id, _ in chunks],
        provider="test",
        model="test-v1",
        dimensions=2,
    )
    assert stored == len(chunks)
    assert store.embedding_count() == len(chunks)
    assert store.embedding_count("test", "test-v1") == len(chunks)
    assert store.embedding_stats() == {"test:test-v1": len(chunks)}
    assert store.stats()["embeddings"] == len(chunks)
    assert store.chunks_for_embedding(provider="test", model="test-v1") == []


def test_embedding_upsert_and_delete_source(store):
    result = ingest(store, make_doc("https://example.com/a", "alpha biome"))
    chunks = store.chunks_for_embedding(provider="test", model="test-v1")
    chunk_id = chunks[0][0]
    store.store_embeddings(
        [(chunk_id, [1.0, 0.0])], provider="test", model="test-v1", dimensions=2
    )
    store.store_embeddings(
        [(chunk_id, [0.0, 1.0])], provider="test", model="test-v1", dimensions=2
    )
    assert store.embedding_count("test", "test-v1") == 1
    assert store.delete_source(result.source_id) is True
    assert store.embedding_count() == 0


def test_changed_content_removes_old_embeddings(store):
    ingest(store, make_doc("https://example.com/a", "alpha biome"))
    chunks = store.chunks_for_embedding(provider="test", model="test-v1")
    store.store_embeddings(
        [(chunk_id, [1.0, 0.0]) for chunk_id, _ in chunks],
        provider="test",
        model="test-v1",
        dimensions=2,
    )
    assert store.embedding_count() == len(chunks)
    ingest(store, make_doc("https://example.com/a", "beta terrain"))
    assert store.embedding_count() == 0


def test_hybrid_ranking_combines_fts_and_vectors(store):
    ingest(store, make_doc("https://example.com/a", "alpha biome"))
    ingest(store, make_doc("https://example.com/b", "beta terrain"))
    chunks = store.chunks_for_embedding(provider="test", model="test-v1")
    by_text = {text: chunk_id for chunk_id, text in chunks}
    store.store_embeddings(
        [
            (by_text["alpha biome"], [1.0, 0.0]),
            (by_text["beta terrain"], [0.0, 1.0]),
        ],
        provider="test",
        model="test-v1",
        dimensions=2,
    )

    fts = store.search("beta", limit=2)
    assert fts[0].text == "beta terrain"

    vector_first = store.search(
        "beta",
        limit=2,
        hybrid=True,
        query_vector=[1.0, 0.0],
        embedding_provider="test",
        embedding_model="test-v1",
        vector_weight=1.0,
        candidate_limit=10,
    )
    assert vector_first[0].text == "alpha biome"
    assert vector_first[0].retrieval == "hybrid"

    fts_first = store.search(
        "beta",
        limit=2,
        hybrid=True,
        query_vector=[1.0, 0.0],
        embedding_provider="test",
        embedding_model="test-v1",
        vector_weight=0.0,
        candidate_limit=10,
    )
    assert fts_first[0].text == "beta terrain"


def test_hybrid_filters_apply_to_vector_candidates(store):
    ingest(
        store,
        make_doc(
            "https://example.com/forge",
            "forge biome",
            version="1.20.1",
            loader=Loader.FORGE,
        ),
    )
    ingest(
        store,
        make_doc(
            "https://example.com/neo",
            "neoforge biome",
            version="1.21.1",
            loader=Loader.NEOFORGE,
        ),
    )
    chunks = store.chunks_for_embedding(provider="test", model="test-v1")
    store.store_embeddings(
        [(chunk_id, [1.0, 0.0]) for chunk_id, _ in chunks],
        provider="test",
        model="test-v1",
        dimensions=2,
    )
    results = store.search(
        "biome",
        version="1.21.1",
        loader="neoforge",
        limit=10,
        hybrid=True,
        query_vector=[1.0, 0.0],
        embedding_provider="test",
        embedding_model="test-v1",
        vector_weight=1.0,
    )
    assert results
    assert {result.loader for result in results} == {Loader.NEOFORGE}
    assert {result.minecraft_version for result in results} <= {"1.21.1", "general"}


def test_hybrid_without_embeddings_falls_back_to_fts(store):
    ingest(store, make_doc("https://example.com/a", "alpha biome"))
    results = store.search(
        "alpha",
        hybrid=True,
        query_vector=[1.0, 0.0],
        embedding_provider="missing",
        embedding_model="missing-v1",
    )
    assert results
    assert results[0].retrieval == "fts"


def test_hybrid_rejects_invalid_vector_weight(store):
    with pytest.raises(KnowledgeError):
        store.search("alpha", hybrid=True, query_vector=[1.0], vector_weight=2.0)
