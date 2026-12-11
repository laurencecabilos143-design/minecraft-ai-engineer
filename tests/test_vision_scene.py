"""Tests for scene-response parsing and observation/guess separation."""

from __future__ import annotations

import json

import pytest

from mcai.errors import VisionProviderError
from mcai.vision.scene import (
    build_comparison_prompt,
    build_scene_prompt,
    extract_json_object,
    parse_comparison_payload,
    parse_scene_payload,
)

from vision_helpers import comparison_payload, scene_payload


def test_extracts_plain_and_fenced_json():
    payload = scene_payload()
    assert extract_json_object(json.dumps(payload)) == payload
    assert extract_json_object("```json\n" + json.dumps(payload) + "\n```") == payload
    assert extract_json_object("Here is the result:\n" + json.dumps(payload)) == payload


def test_extract_rejects_missing_or_invalid_json():
    with pytest.raises(VisionProviderError, match="empty"):
        extract_json_object("")
    with pytest.raises(VisionProviderError, match="JSON object"):
        extract_json_object("no json here")
    with pytest.raises(VisionProviderError, match="invalid JSON"):
        extract_json_object("{not json}")


def test_scene_parser_separates_observations_guesses_and_problems():
    analysis, warnings = parse_scene_payload(scene_payload())

    assert warnings == ()
    assert len(analysis.observations) == 2
    assert analysis.observations[0].category == "trees"
    assert analysis.observations[0].confidence == 0.86
    assert len(analysis.guesses) == 1
    assert analysis.guesses[0].category == "terrain"
    assert len(analysis.problems) == 1
    assert analysis.problems[0].severity == "medium"
    assert len(analysis.suggestions) == 2


def test_unknown_category_is_mapped_with_warning():
    payload = {
        "summary": "",
        "observations": [
            {"category": "lava-river", "statement": "Lava is visible.", "confidence": 0.5}
        ],
    }
    analysis, warnings = parse_scene_payload(payload)
    assert analysis.observations[0].category == "other"
    assert warnings
    assert "lava_river" in warnings[0]


def test_alias_categories_are_normalized():
    payload = {
        "observations": [
            {"category": "forest", "statement": "Trees are dense.", "confidence": 0.5}
        ]
    }
    analysis, warnings = parse_scene_payload(payload)
    assert analysis.observations[0].category == "forest_density"
    assert warnings == ()


def test_invalid_confidence_and_missing_statements_are_rejected():
    with pytest.raises(VisionProviderError, match="between 0 and 1"):
        parse_scene_payload(
            {"observations": [{"category": "trees", "statement": "x", "confidence": 2}]}
        )
    with pytest.raises(VisionProviderError, match="statement"):
        parse_scene_payload({"observations": [{"category": "trees"}]})
    with pytest.raises(VisionProviderError, match="must be a list"):
        parse_scene_payload({"observations": "not a list"})


def test_comparison_parser_reads_differences_and_similarity():
    parsed, warnings = parse_comparison_payload(comparison_payload())

    assert warnings == ()
    assert parsed.estimated_similarity == 0.61
    assert len(parsed.differences) == 2
    assert parsed.differences[0].category == "forest_density"
    assert parsed.differences[1].severity == "high"
    assert parsed.analysis.summary.startswith("The generated scene")


def test_prompts_require_separation_and_forbid_unmeasured_similarity_claims():
    scene_prompt = build_scene_prompt("Focus on cliffs.")
    comparison_prompt = build_comparison_prompt("Check tree placement.")

    assert "observations" in scene_prompt
    assert "guesses" in scene_prompt
    assert "Focus on cliffs." in scene_prompt
    assert "REFERENCE" in comparison_prompt
    assert "NOT a pixel metric" in comparison_prompt
    assert "Never claim pixel-perfect" in comparison_prompt
    assert "Check tree placement." in comparison_prompt
