"""CLI tests for vision inspection, analysis, comparison, and reports."""

from __future__ import annotations

import json
from pathlib import Path

from mcai.cli import main

from vision_helpers import FakeVisionProvider, comparison_payload, scene_payload


def test_vision_inspect_reports_metadata_without_analysis(capsys):
    result = main(
        [
            "vision",
            "inspect",
            "--image",
            "tests/fixtures/vision/sample.png",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["analysis_status"] == "not_analyzed"
    assert payload["provider"]["provider"] == "none"
    assert payload["images"][0]["format"] == "png"
    assert "no vision provider was called" in payload["note"]


def test_vision_analyze_without_provider_fails_without_claiming_analysis(capsys):
    result = main(
        [
            "vision",
            "analyze",
            "--image",
            "tests/fixtures/vision/sample.png",
        ]
    )
    captured = capsys.readouterr()

    assert result == 2
    assert "no vision provider" in captured.err
    assert "analyzed" not in captured.out


def test_vision_analyze_with_injected_provider_writes_report(tmp_path, monkeypatch, capsys):
    provider = FakeVisionProvider(scene_payload())
    monkeypatch.setattr(
        "mcai.vision.service.create_vision_provider",
        lambda *args, **kwargs: provider,
    )
    output = tmp_path / "report.json"
    result = main(
        [
            "vision",
            "analyze",
            "--image",
            "tests/fixtures/vision/sample.png",
            "--output",
            str(output),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["status"] == "analyzed"
    assert payload["provider_processed"] is True
    assert output.is_file()
    assert output.with_suffix(".md").is_file()


def test_vision_compare_with_injected_provider(tmp_path, monkeypatch, capsys):
    provider = FakeVisionProvider(comparison_payload())
    monkeypatch.setattr(
        "mcai.vision.service.create_vision_provider",
        lambda *args, **kwargs: provider,
    )
    result = main(
        [
            "vision",
            "compare",
            "--reference",
            "tests/fixtures/vision/sample.png",
            "--generated",
            "tests/fixtures/vision/sample.png",
            "--output",
            str(tmp_path / "comparison.json"),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["kind"] == "comparison"
    assert payload["comparison"]["measured"] is False
    assert payload["comparison"]["exact_bytes_match"] is True


def test_vision_report_reads_saved_report(tmp_path, monkeypatch, capsys):
    provider = FakeVisionProvider(scene_payload())
    monkeypatch.setattr(
        "mcai.vision.service.create_vision_provider",
        lambda *args, **kwargs: provider,
    )
    output = tmp_path / "report.json"
    assert main(
        [
            "vision",
            "analyze",
            "--image",
            "tests/fixtures/vision/sample.png",
            "--output",
            str(output),
            "--json",
        ]
    ) == 0
    capsys.readouterr()

    result = main(["vision", "report", "--path", str(output), "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["report_id"]
    assert payload["status"] == "analyzed"


def test_vision_invalid_image_is_rejected(capsys, tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    result = main(["vision", "inspect", "--image", str(bad), "--json"])
    captured = capsys.readouterr()

    assert result == 2
    assert "unsupported" in captured.err


def test_vision_analyze_from_runtime_directory_keeps_provenance(
    tmp_path, monkeypatch, capsys
):
    runtime_dir = tmp_path / "runtime" / "run-1"
    (runtime_dir / "project" / "run").mkdir(parents=True)
    (runtime_dir / "screenshots").mkdir()
    from vision_helpers import write_png

    write_png(runtime_dir / "screenshots" / "scene.png")
    run = {
        "run_id": "run-1",
        "project_name": "demo",
        "project_root": str(tmp_path / "project"),
        "loader": "forge",
        "minecraft_version": "1.20.1",
        "loader_version": "47.2.0",
        "side": "client",
        "world_name": "mcai-test",
        "seed": "0",
        "image": "example/client:latest",
        "engine": "docker",
        "container_name": "mcai-run-1",
        "runtime_dir": str(runtime_dir),
        "project_snapshot": "project",
        "command": [],
        "state": "prepared",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    (runtime_dir / "run.json").write_text(json.dumps(run), encoding="utf-8")
    provider = FakeVisionProvider(scene_payload())
    monkeypatch.setattr(
        "mcai.vision.service.create_vision_provider",
        lambda *args, **kwargs: provider,
    )

    result = main(
        [
            "vision",
            "analyze",
            "--runtime-dir",
            str(runtime_dir),
            "--output",
            str(tmp_path / "runtime-report.json"),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["images"][0]["source"] == "runtime"
    assert payload["images"][0]["runtime_run_id"] == "run-1"
