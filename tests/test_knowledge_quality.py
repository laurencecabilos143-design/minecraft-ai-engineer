"""Tests for research-quality ranking, answer selection, and prose filtering."""

from __future__ import annotations

from mcai.knowledge.answer import AnswerComposer
from mcai.knowledge.models import Loader, SearchResult, SourceType, Verification
from mcai.knowledge.query import analyze_query
from mcai.knowledge.ranking import rank_results
from mcai.knowledge.text import prose_quality

WIKI_TEXT = (
    "Biome definition (Java Edition)\n"
    "Biomes are stored as JSON files within a data pack in the path "
    "data/<namespace>/worldgen/biome.\n"
    "[Boolean] has_precipitation: Determines whether or not the biome has precipitation.\n"
    "[Float] temperature: Controls gameplay features like grass and foliage color.\n"
    "[NBT Compound / JSON Object] effects: Ambient effects in this biome.\n"
    "Beach #1463a5 #3d57d6 Snowy Taiga #205e83 Dripstone Caves Deep Dark"
)

OFFICIAL_TEXT = (
    "Datapack registry objects can be generated for a mod by constructing a new "
    "DatapackBuiltinEntriesProvider and providing a RegistrySetBuilder. "
    "ConfiguredFeature and PlacedFeature are datapack registry objects."
)


def result(
    chunk_id: int,
    text: str,
    *,
    title: str,
    url: str,
    source_type: SourceType,
    verification: Verification,
    version: str = "1.20.x",
    loader: Loader = Loader.FORGE,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        source_id=chunk_id,
        title=title,
        url=url,
        publisher="Publisher",
        source_type=source_type,
        minecraft_version=version,
        loader=loader,
        verification=verification,
        retrieved_at="2026-12-11T06:00:00Z",
        text=text,
        score=1.0,
    )


def wiki_result() -> SearchResult:
    return result(
        1,
        WIKI_TEXT,
        title="Biome definition (Java Edition) - Minecraft Wiki",
        url="https://minecraft.wiki/w/Biome_definition_(Java_Edition)",
        source_type=SourceType.WIKI,
        verification=Verification.COMMUNITY,
        version="general",
        loader=Loader.VANILLA,
    )


def official_result() -> SearchResult:
    return result(
        2,
        OFFICIAL_TEXT,
        title="Datapack Registry Object Generation - Forge Docs 1.20.x",
        url="https://docs.minecraftforge.net/en/1.20.x/datagen/server/datapackregistries/",
        source_type=SourceType.OFFICIAL_DOCS,
        verification=Verification.VERIFIED,
    )


def test_custom_biome_ranking_prefers_biome_schema_over_registry_datagen():
    analysis = analyze_query(
        "How do I create and register a custom biome in Forge 1.20.1?"
    )
    ranked = rank_results(analysis, [official_result(), wiki_result()], limit=2)
    assert ranked[0].title.startswith("Biome definition")
    assert ranked[1].title.startswith("Datapack Registry Object Generation")


def test_answer_includes_biome_path_and_skips_color_table():
    answer = AnswerComposer().compose(
        "How do I create and register a custom biome in Forge 1.20.1?",
        [wiki_result(), official_result()],
        minecraft_version="1.20.1",
        loader="forge",
    )
    assert "data/<namespace>/worldgen/biome" in answer.answer
    assert "has_precipitation" in answer.answer
    assert "#1463a5" not in answer.answer
    assert "No retrieved source title closely matches" not in answer.answer
    community = answer.answer.split("### Community references", 1)[1]
    first_bullet = next(
        line for line in community.splitlines() if line.startswith("- ")
    )
    assert "worldgen/biome" in first_bullet


def test_prose_quality_rejects_color_tables_and_navigation_lists():
    assert prose_quality(
        "Beach #1463a5 #3d57d6 Snowy Taiga #205e83 Dripstone Caves Deep Dark"
    ) < 0.25
    assert prose_quality(
        "Chat type Enchantment Enchantment provider Font definition Painting variant "
        "Banner pattern Instrument Jukebox song Trial spawner configuration Mob variants"
    ) < 0.25
    assert prose_quality(
        "Biomes are stored as JSON files within a data pack in the path "
        "data/<namespace>/worldgen/biome."
    ) >= 0.25
