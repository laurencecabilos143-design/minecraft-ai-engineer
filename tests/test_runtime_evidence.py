"""Tests for conservative runtime evidence parsing."""

from __future__ import annotations

from mcai.runtime.evidence import detect_world, parse_loaded_mods
from mcai.runtime.models import RuntimeRun


def _run(side: str = "server", world: str = "testworld") -> RuntimeRun:
    return RuntimeRun(
        run_id="run-1",
        project_name="example",
        project_root="/tmp/project",
        loader="forge",
        minecraft_version="1.20.1",
        loader_version="47.2.0",
        side=side,
        world_name=world,
        seed="1",
        image="test:latest",
        engine="docker",
        container_name="mcai-runtime-run-1",
        runtime_dir="/tmp/runtime/run-1",
        project_snapshot="project",
        command=(),
        state="prepared",
        created_at="2026-12-11T00:00:00Z",
        updated_at="2026-12-11T00:00:00Z",
    )


def test_parse_loaded_mods_requires_marker_and_deduplicates():
    text = (
        "- unrelated 1.0\n"
        "Loading 2 mods:\n"
        "\t- examplemod 1.0.0\n"
        "\t- forge 47.2.0\n"
        "\t- examplemod 1.0.0\n"
    )
    mods = parse_loaded_mods(text)
    assert [(item.mod_id, item.version) for item in mods] == [
        ("examplemod", "1.0.0"),
        ("forge", "47.2.0"),
    ]


def test_world_log_without_level_dat_is_unverified(tmp_path):
    runtime_dir = tmp_path / "runtime"
    project = runtime_dir / "project"
    (project / "run" / "world" / "testworld").mkdir(parents=True)
    status = detect_world(
        _run(),
        runtime_dir,
        project,
        "Preparing start region for dimension minecraft:overworld\nDone (1.0s)!",
    )

    assert status.level_dat_present is False
    assert status.generated is False
    assert status.loaded is False
    assert status.status == "log_only_unverified"


def test_world_data_without_log_is_not_claimed_as_generated(tmp_path):
    runtime_dir = tmp_path / "runtime"
    project = runtime_dir / "project"
    world = project / "run" / "world" / "testworld"
    world.mkdir(parents=True)
    (world / "level.dat").write_bytes(b"level")
    status = detect_world(_run(), runtime_dir, project, "no world markers here")

    assert status.level_dat_present is True
    assert status.generated is False
    assert status.status == "data_present_unverified"


def test_world_is_verified_only_with_data_and_log_markers(tmp_path):
    runtime_dir = tmp_path / "runtime"
    project = runtime_dir / "project"
    world = project / "run" / "world" / "testworld"
    world.mkdir(parents=True)
    (world / "level.dat").write_bytes(b"level")
    status = detect_world(
        _run(),
        runtime_dir,
        project,
        "Preparing start region for dimension minecraft:overworld\nDone (1.0s)!",
    )

    assert status.generated is True
    assert status.loaded is True
    assert status.status == "verified"
    assert status.world_dir == "project/run/world/testworld"
