"""Tests for vision orchestration, structured reports, and comparison semantics."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from mcai.config import Settings, VisionSettings
from mcai.errors import VisionError, VisionProviderError, VisionUnavailable
from mcai.vision.images import load_image
from mcai.vision.service import VisionService

from vision_helpers import (
    FailingVisionProvider,
    FakeVisionProvider,
    comparison_payload,
    scene_payload,
    write_png,
)


def _service(tmp_path, provider=None, **vision_kwargs):
    settings = Settings(
        vision=replace(VisionSettings(report_root=tmp_path / "reports"), **vision_kwargs)
    )
    return VisionService(settings, provider=provider)


def _image(tmp_path, name="scene.png", width=64, height=48, rgb=(80, 150, 90)):
    return load_image(
        write_png(tmp_path / name, width, height, rgb),
        VisionSettings(),
    )


def test_analyze_creates_structured_report_and_persists_json_and_markdown(tmp_path):
    provider = FakeVisionProvider(scene_payload())
    service = _service(tmp_path, provider)
    image = _image(tmp_path)

    report = service.analyze([image], prompt="Focus on forest gaps.")

    assert report.status == "analyzed"
    assert report.provider_processed is True
    assert report.provider == "fake"
    assert report.model == "fake-vision-1"
    assert report.kind == "scene"
    assert len(report.images) == 1
    assert len(report.analysis.observations) == 2
    assert len(report.analysis.guesses) == 1
    assert provider.calls[0]["max_tokens"] == 1600
    assert provider.calls[0]["temperature"] == 0.1
    assert "Focus on forest gaps." in provider.calls[0]["prompt"]

    path = report.report_path
    assert path.endswith("report.json")
    data = json.loads(open(path, encoding="utf-8").read())
    assert data["status"] == "analyzed"
    assert data["provider_processed"] is True
    markdown = open(path[:-5] + ".md", encoding="utf-8").read()
    assert "Observed features" in markdown
    assert "Guesses (not confirmed)" in markdown
    assert "pixel-perfect or objective" in markdown
    assert "model-generated" in markdown


def test_analyze_refuses_to_claim_analysis_without_a_provider(tmp_path):
    service = _service(tmp_path)
    image = _image(tmp_path)

    with pytest.raises(VisionUnavailable):
        service.analyze([image])
    assert not (tmp_path / "reports").exists()


def test_provider_failure_does_not_create_a_report(tmp_path):
    service = _service(tmp_path, FailingVisionProvider())
    image = _image(tmp_path)

    with pytest.raises(VisionProviderError, match="simulated"):
        service.analyze([image])
    assert not (tmp_path / "reports").exists()


def test_invalid_provider_output_does_not_create_a_report(tmp_path):
    service = _service(tmp_path, FakeVisionProvider("not JSON"))
    image = _image(tmp_path)

    with pytest.raises(VisionProviderError, match="JSON object"):
        service.analyze([image])
    assert not (tmp_path / "reports").exists()


def test_compare_records_dimensions_bytes_and_non_objective_similarity(tmp_path):
    provider = FakeVisionProvider(comparison_payload())
    service = _service(tmp_path, provider)
    reference = _image(tmp_path, "reference.png", 64, 48)
    generated = _image(tmp_path, "generated.png", 64, 48, (90, 100, 110))

    report = service.compare(reference, generated, prompt="Compare the river.")

    assert report.kind == "comparison"
    assert report.comparison is not None
    assert report.comparison.dimensions_match is True
    assert report.comparison.exact_bytes_match is False
    assert report.images[0].role == "reference"
    assert report.images[1].role == "generated"
    assert report.comparison.measured is False
    assert report.comparison.estimated_similarity == 0.61
    assert report.comparison.similarity_basis == "vision_model_estimate"
    assert len(report.differences) == 2
    assert "No pixel-level similarity metric" in report.comparison.notes[0]
    assert "Compare the river." in provider.calls[0]["prompt"]


def test_compare_detects_exact_byte_equality_without_claiming_pixel_metric(tmp_path):
    service = _service(tmp_path, FakeVisionProvider(comparison_payload()))
    image = _image(tmp_path)
    report = service.compare(image, image)

    assert report.comparison is not None
    assert report.comparison.exact_bytes_match is True
    assert report.comparison.measured is False
    assert "Exact-byte equality" in report.comparison.notes[0]


def test_report_roundtrip_and_latest_report(tmp_path):
    service = _service(tmp_path, FakeVisionProvider(scene_payload()))
    report = service.analyze([_image(tmp_path)])
    loaded = service.latest_report(report.report_path)
    latest = service.latest_report()

    assert loaded.to_dict() == report.to_dict()
    assert latest.report_id == report.report_id
    assert latest.provider_processed is True


def test_custom_output_path_writes_report(tmp_path):
    service = _service(tmp_path, FakeVisionProvider(scene_payload()))
    output = tmp_path / "custom" / "report.json"
    report = service.analyze([_image(tmp_path)], output=output)

    assert report.report_path == str(output)
    assert output.is_file()
    assert output.with_suffix(".md").is_file()


def test_prompt_and_image_limits_are_enforced(tmp_path):
    service = _service(tmp_path, FakeVisionProvider(scene_payload()), max_images=1)
    first = _image(tmp_path, "one.png")
    second = _image(tmp_path, "two.png")
    with pytest.raises(VisionError, match="max_images"):
        service.analyze([first, second])

    limited_prompt = _service(
        tmp_path, FakeVisionProvider(scene_payload()), max_prompt_chars=3
    )
    with pytest.raises(VisionError, match="max_prompt_chars"):
        limited_prompt.analyze([first], prompt="too long")

    one_image_service = _service(
        tmp_path, FakeVisionProvider(comparison_payload()), max_images=1
    )
    with pytest.raises(VisionError, match="at least 2"):
        one_image_service.compare(first, second)
