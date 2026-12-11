"""Tests for Phase 4 runtime screenshot discovery and provenance."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcai.config import Settings, VisionSettings
from mcai.errors import VisionError
from mcai.vision.runtime import (
    load_runtime_images,
    runtime_screenshots_from_dir,
)
from mcai.vision.service import VisionService

from vision_helpers import FakeVisionProvider, scene_payload, write_png


def _make_runtime(tmp_path: Path, *, with_screenshot: bool = True) -> Path:
    runtime_dir = tmp_path / "runtime" / "run-1"
    (runtime_dir / "project" / "run").mkdir(parents=True)
    (runtime_dir / "screenshots").mkdir()
    if with_screenshot:
        write_png(runtime_dir / "screenshots" / "scene.png", 64, 48)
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
    return runtime_dir


def test_discovers_runtime_screenshots_and_provenance(tmp_path):
    runtime_dir = _make_runtime(tmp_path)
    screenshots = runtime_screenshots_from_dir(runtime_dir)

    assert len(screenshots) == 1
    assert screenshots[0].run_id == "run-1"
    assert screenshots[0].side == "client"
    assert screenshots[0].loader == "forge"
    assert screenshots[0].evidence.kind == "screenshot"
    assert screenshots[0].path.name == "scene.png"


def test_loaded_runtime_image_keeps_source_and_run_id(tmp_path):
    runtime_dir = _make_runtime(tmp_path)
    screenshots = runtime_screenshots_from_dir(runtime_dir)
    settings = Settings(vision=VisionSettings(report_root=tmp_path / "reports"))

    images = load_runtime_images(screenshots, settings)

    assert images[0].info.source == "runtime"
    assert images[0].info.runtime_run_id == "run-1"
    assert images[0].info.path == "screenshots/scene.png"


def test_analyze_runtime_screenshot_records_runtime_evidence(tmp_path):
    runtime_dir = _make_runtime(tmp_path)
    screenshots = runtime_screenshots_from_dir(runtime_dir)
    settings = Settings(vision=VisionSettings(report_root=tmp_path / "reports"))
    service = VisionService(settings, provider=FakeVisionProvider(scene_payload()))

    images = load_runtime_images(screenshots, settings)
    report = service.analyze(images)

    assert report.status == "analyzed"
    assert report.images[0].source == "runtime"
    assert report.images[0].runtime_run_id == "run-1"
    assert report.images[0].path == "screenshots/scene.png"


def test_runtime_without_screenshots_is_not_claimed_as_analyzed(tmp_path):
    runtime_dir = _make_runtime(tmp_path, with_screenshot=False)
    screenshots = runtime_screenshots_from_dir(runtime_dir)
    settings = Settings(vision=VisionSettings(report_root=tmp_path / "reports"))

    assert screenshots == ()
    with pytest.raises(VisionError, match="no screenshot"):
        load_runtime_images(screenshots, settings)


def test_runtime_directory_must_exist(tmp_path):
    with pytest.raises(VisionError, match="not found"):
        runtime_screenshots_from_dir(tmp_path / "missing")
