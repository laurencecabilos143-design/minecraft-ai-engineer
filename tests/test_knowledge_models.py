"""Tests for knowledge records and version normalization."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from mcai.errors import KnowledgeError
from mcai.knowledge.models import (
    KnowledgeDocument,
    Loader,
    SearchResult,
    SourceSpec,
    SourceType,
    Verification,
    content_hash,
    isoformat_z,
    normalize_loader,
    normalize_version,
)


def test_normalize_version_exact_and_family():
    assert normalize_version("1.21.1").exact == "1.21.1"
    assert normalize_version("1.21.1").family == "1.21"
    assert normalize_version("1.21.x").exact == "1.21.x"
    assert normalize_version("1.21.x").family == "1.21"
    assert normalize_version("1.20").family == "1.20"
    assert normalize_version("").exact == "general"
    assert normalize_version("GENERAL").exact == "general"


def test_normalize_version_rejects_non_versions():
    with pytest.raises(KnowledgeError):
        normalize_version("latest")
    with pytest.raises(KnowledgeError):
        normalize_version("1")


def test_loader_aliases():
    assert normalize_loader("NeoForge") is Loader.NEOFORGE
    assert normalize_loader("neo-forge") is Loader.NEOFORGE
    assert normalize_loader("minecraftforge") is Loader.FORGE
    assert normalize_loader("minecraft") is Loader.VANILLA
    with pytest.raises(KnowledgeError):
        normalize_loader("bukkit")


def test_source_spec_normalizes_and_validates():
    spec = SourceSpec(
        url="https://example.com/page",
        source_type="wiki",
        minecraft_version="1.21.1",
        loader="NeoForge",
        verification="tutorial",
    )
    assert spec.source_type is SourceType.WIKI
    assert spec.loader is Loader.NEOFORGE
    assert spec.verification is Verification.UNVERIFIED
    assert spec.version_family == "1.21"

    with pytest.raises(KnowledgeError):
        SourceSpec(url="ftp://example.com", source_type="wiki")
    with pytest.raises(KnowledgeError):
        SourceSpec(url="https://example.com", source_type="nope")
    with pytest.raises(KnowledgeError):
        SourceSpec(url="https://example.com", source_type="wiki", metadata="nope")


def test_document_hash_title_and_required_fields():
    spec = SourceSpec(
        url="https://example.com/biome",
        source_type=SourceType.WIKI,
        title="",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.COMMUNITY,
    )
    moment = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)
    doc = KnowledgeDocument.from_spec(spec, "A biome is a region.", retrieved_at=moment)
    assert doc.title == "https://example.com/biome"
    assert doc.content_hash == content_hash("A biome is a region.")
    assert doc.version_family == "1.21"
    assert doc.retrieved_at == moment

    with pytest.raises(KnowledgeError):
        KnowledgeDocument.from_spec(spec, "   ")
    with pytest.raises(KnowledgeError):
        KnowledgeDocument(
            url="https://example.com",
            title="x",
            content="x",
            source_type=SourceType.WIKI,
            publisher="",
            minecraft_version="1.21.1",
            loader=Loader.NEOFORGE,
            verification=Verification.COMMUNITY,
            retrieved_at=None,  # type: ignore[arg-type]
        )


def test_search_result_citation_and_dict():
    result = SearchResult(
        chunk_id=1,
        source_id=2,
        title="Biome Modifiers",
        url="https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier",
        publisher="NeoForged",
        source_type=SourceType.OFFICIAL_DOCS,
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        retrieved_at="2026-12-11T06:00:00Z",
        text="Add features to biomes.",
        score=1.5,
    )
    assert "https://docs.neoforged.net" in result.citation
    assert "retrieved 2026-12-11" in result.citation
    data = result.to_dict()
    assert data["loader"] == "neoforge"
    assert data["source_type"] == "official_docs"


def test_isoformat_z_normalizes_naive_and_aware_datetimes():
    naive = datetime(2026, 12, 11, 6, 0)
    aware = datetime(2026, 12, 11, 7, 0, tzinfo=timezone.utc)
    assert isoformat_z(naive) == "2026-12-11T06:00:00Z"
    assert isoformat_z(aware) == "2026-12-11T07:00:00Z"
