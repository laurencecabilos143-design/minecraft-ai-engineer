"""Tests for cited, version-safe answer composition."""

from __future__ import annotations

import json

import pytest

from mcai.knowledge.answer import AnswerComposer
from mcai.knowledge.models import Loader, SearchResult, SourceType, Verification


def result(
    chunk_id: int,
    text: str,
    *,
    title: str = "Biome Modifiers",
    url: str = "https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier",
    version: str = "1.21.1",
    loader: Loader = Loader.NEOFORGE,
    verification: Verification = Verification.VERIFIED,
    source_type: SourceType = SourceType.OFFICIAL_DOCS,
    source_id: int | None = None,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        source_id=source_id if source_id is not None else chunk_id,
        title=title,
        url=url,
        publisher="NeoForged",
        source_type=source_type,
        minecraft_version=version,
        loader=loader,
        verification=verification,
        retrieved_at="2026-12-11T06:00:00Z",
        text=text,
        score=1.0,
    )


def key_finding_lines(answer: str) -> list[str]:
    start = answer.index("## Key findings")
    end = answer.index("## Version and loader notes")
    return [
        line for line in answer[start:end].splitlines() if line.startswith("- ")
    ]


def test_answer_has_cited_findings_and_source_metadata():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "Biome modifiers add placed features to biomes. "
                "Use a biome modifier to add features to a biome.",
            )
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    lines = key_finding_lines(answer.answer)
    assert lines
    assert all("[1]" in line for line in lines)
    assert "https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier" in answer.answer
    assert "Minecraft 1.21.1 | neoforge | verified" in answer.answer
    assert len(answer.citations) == 1
    assert answer.citations[0].to_dict()["verification"] == "verified"


def test_answer_excludes_wrong_loader():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "Forge uses a different biome modifier API.",
                url="https://docs.minecraftforge.net/en/1.20.x/",
                version="1.20.x",
                loader=Loader.FORGE,
                title="Forge Docs",
            ),
            result(
                2,
                "NeoForge biome modifiers add placed features to biomes.",
            ),
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert "Excluded a forge source" in answer.answer
    assert "https://docs.minecraftforge.net" not in answer.answer
    assert all(citation.loader is Loader.NEOFORGE for citation in answer.citations)


def test_answer_excludes_wrong_version():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "NeoForge biome modifiers add features.",
                version="1.20.1",
                loader=Loader.NEOFORGE,
                url="https://example.com/old",
            )
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert "do not have enough stored" in answer.answer
    assert answer.citations == ()
    assert any("Excluded a Minecraft 1.20.1 source" in warning for warning in answer.warnings)


def test_same_family_version_allowed_unless_strict():
    results = [result(1, "Biome modifiers add features to biomes.", version="1.21.x")]
    composer = AnswerComposer()
    loose = composer.compose(
        "How do I add features to a biome?",
        results,
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    strict = composer.compose(
        "How do I add features to a biome?",
        results,
        minecraft_version="1.21.1",
        loader="neoforge",
        strict=True,
    )
    assert loose.citations
    assert strict.citations == ()
    assert "do not have enough stored" in strict.answer


def test_only_unverified_material_is_labeled():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "Custom biome tutorials show how to add features to a biome.",
                verification=Verification.UNVERIFIED,
                title="Tutorial",
                url="https://youtube.com/watch?v=x",
                source_type=SourceType.YOUTUBE,
            )
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert "Unverified tutorial material" in answer.answer
    assert any("Only unverified tutorial material" in warning for warning in answer.warnings)


def test_no_results_is_insufficient():
    answer = AnswerComposer().compose(
        "How do I create a custom dimension?",
        [],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert "do not have enough stored" in answer.answer
    assert answer.citations == ()
    assert answer.coverage == 0.0


def test_verified_only_excludes_unverified():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "Custom biome tutorials show how to add features to a biome.",
                verification=Verification.UNVERIFIED,
            )
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
        verified_only=True,
    )
    assert answer.citations == ()
    assert any("Excluded a unverified source" in warning for warning in answer.warnings)


def test_answer_prefers_verified_prose_and_caps_unverified():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(
                1,
                "Biome modifiers add placed features to biomes. "
                "Use a biome modifier to add features to a biome. "
                "public class X { // code fragment }",
            ),
            result(
                2,
                "Custom biome tutorial: add features to a biome with a custom biome "
                "feature and a custom biome modifier. This is a tutorial.",
                verification=Verification.UNVERIFIED,
                title="Tutorial",
                url="https://youtube.com/watch?v=x",
                source_type=SourceType.YOUTUBE,
            ),
            result(
                3,
                "Another custom biome tutorial adds features to a biome. "
                "This is also unverified.",
                verification=Verification.UNVERIFIED,
                title="Tutorial 2",
                url="https://youtube.com/watch?v=y",
                source_type=SourceType.YOUTUBE,
            ),
            result(
                4,
                "A third custom biome tutorial adds features to a biome. "
                "This is unverified too.",
                verification=Verification.UNVERIFIED,
                title="Tutorial 3",
                url="https://youtube.com/watch?v=z",
                source_type=SourceType.YOUTUBE,
            ),
        ],
        minecraft_version="1.21.1",
        loader="neoforge",
        max_findings=8,
    )
    assert "Biome modifiers add placed features" in answer.answer
    assert "public class X" not in answer.answer
    assert answer.answer.count("youtube.com") <= 2
    assert any("Some findings are from unverified tutorials" in warning for warning in answer.warnings)


def test_general_loader_warns_about_mixed_loaders():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [
            result(1, "Forge biome modifiers add features to biomes.", loader=Loader.FORGE),
            result(
                2,
                "NeoForge biome modifiers add features to biomes.",
                loader=Loader.NEOFORGE,
            ),
        ],
        minecraft_version="1.21.1",
        loader="general",
    )
    assert "Do not combine Forge and NeoForge" in answer.answer
    assert any("spans multiple mod loaders" in warning for warning in answer.warnings)


def test_partial_coverage_warns():
    answer = AnswerComposer().compose(
        "How do I create a custom dimension?",
        [result(1, "Biome modifiers add features to biomes.")],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert any("cover only part of the question" in warning for warning in answer.warnings)


def test_answer_dict_is_json_serializable():
    answer = AnswerComposer().compose(
        "How do I add features to a biome?",
        [result(1, "Biome modifiers add features to biomes.")],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    payload = answer.to_dict()
    assert json.loads(json.dumps(payload))["citations"]
    assert payload["results"][0]["url"].startswith("https://")


def test_empty_question_raises():
    with pytest.raises(ValueError):
        AnswerComposer().compose(
            "   ", [], minecraft_version="1.21.1", loader="neoforge"
        )


def test_title_mismatch_warns_and_is_exposed_in_json():
    answer = AnswerComposer().compose(
        "How do I create a custom dimension?",
        [result(1, "Biome modifiers add features to biomes.", title="Biome Modifiers")],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert answer.title_coverage < 0.75
    assert any("source title" in warning for warning in answer.warnings)
    assert answer.to_dict()["title_coverage"] == answer.title_coverage


def test_title_plural_match_does_not_warn():
    answer = AnswerComposer().compose(
        "How do I use a biome modifier?",
        [result(1, "Biome modifiers add features to biomes.", title="Biome Modifiers")],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    assert answer.title_coverage == 1.0
    assert not any("source title" in warning for warning in answer.warnings)
