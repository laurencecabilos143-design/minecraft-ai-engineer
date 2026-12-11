"""Tests for runtime preparation, launch, status, stop, and reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcai.errors import RuntimeFailure

from runtime_helpers import (
    copy_project,
    make_service,
    make_settings,
    write_fake_engine,
    write_jdk,
)


def test_prepare_snapshots_project_outside_source(tmp_path):
    project_root = copy_project(tmp_path)
    source_build = (project_root / "build.gradle").read_text(encoding="utf-8")
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))

    run = service.prepare(
        side="server", world_name="testworld", seed="12345", accept_eula=True
    )

    runtime_dir = Path(run.runtime_dir)
    snapshot = runtime_dir / run.project_snapshot
    assert run.state == "prepared"
    assert runtime_dir.is_dir()
    assert not runtime_dir.is_relative_to(project_root)
    assert (snapshot / "build.gradle").is_file()
    assert (snapshot / "run" / "server.properties").is_file()
    assert (snapshot / "run" / "eula.txt").read_text(encoding="utf-8").strip() == "eula=true"
    assert (runtime_dir / "run.json").is_file()
    assert (project_root / "build.gradle").read_text(encoding="utf-8") == source_build
    assert not (project_root / "run").exists()
    assert run.command == (
        "timeout",
        "--signal=TERM",
        "--kill-after=10s",
        "900s",
        "./gradlew",
        "--offline",
        "--no-daemon",
        "runServer",
    )


def test_prepare_client_creates_screenshot_directory(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))

    run = service.prepare(side="client", world_name="clientworld")

    snapshot = Path(run.runtime_dir) / run.project_snapshot
    assert (snapshot / "run" / "screenshots").is_dir()
    assert not (snapshot / "run" / "server.properties").exists()
    assert "runClient" in run.command


def test_prepare_rejects_runtime_root_inside_project(tmp_path):
    project_root = copy_project(tmp_path)
    settings = make_settings(
        tmp_path,
        engine=write_fake_engine(tmp_path),
        runtime_root=project_root / "runtime",
    )
    service = make_service(project_root, tmp_path, settings=settings)

    with pytest.raises(RuntimeFailure, match="separate"):
        service.prepare()


def test_prepare_rejects_unsafe_world_name(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))

    with pytest.raises(RuntimeFailure, match="world name"):
        service.prepare(world_name="../escape")


def test_launch_requires_approval(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    service.prepare(accept_eula=True)

    with pytest.raises(RuntimeFailure, match="--approve"):
        service.launch()


def test_launch_requires_accepted_eula_for_server(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    service.prepare(accept_eula=False)

    with pytest.raises(RuntimeFailure, match="EULA"):
        service.launch(approve=True)


def test_launch_requires_container_engine(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=None)
    service.prepare(accept_eula=True)

    with pytest.raises(RuntimeFailure, match="No docker or podman"):
        service.launch(approve=True)


def test_launch_requires_configured_image(tmp_path):
    project_root = copy_project(tmp_path)
    engine = write_fake_engine(tmp_path)
    service = make_service(
        project_root,
        tmp_path,
        engine=engine,
        settings=make_settings(tmp_path, engine=engine, images=False),
    )
    service.prepare(accept_eula=True)

    with pytest.raises(RuntimeFailure, match="no container image"):
        service.launch(approve=True)


def test_launch_failure_is_retained(tmp_path):
    project_root = copy_project(tmp_path)
    engine = write_fake_engine(tmp_path, mode="failure")
    service = make_service(project_root, tmp_path, engine=engine)
    run = service.prepare(accept_eula=True)

    with pytest.raises(RuntimeFailure, match="container launch failed"):
        service.launch(approve=True)

    failed = service.load_run(run.run_id)
    assert failed.state == "failed"
    assert any("simulated container failure" in item for item in failed.errors)


def test_launch_timeout_is_retained(tmp_path):
    project_root = copy_project(tmp_path)
    engine = write_fake_engine(tmp_path, mode="timeout")
    service = make_service(project_root, tmp_path, engine=engine)
    run = service.prepare(accept_eula=True)

    with pytest.raises(RuntimeFailure, match="timed out"):
        service.launch(approve=True, timeout=0.2)

    failed = service.load_run(run.run_id)
    assert failed.state == "failed"
    assert any("timed out" in item for item in failed.errors)


def test_launch_status_stop_workflow(tmp_path):
    project_root = copy_project(tmp_path)
    engine = write_fake_engine(tmp_path)
    service = make_service(project_root, tmp_path, engine=engine)
    prepared = service.prepare(accept_eula=True)

    launched = service.launch(approve=True)
    assert launched.state == "container_started"
    assert launched.container_id == "a" * 64
    invocation = json.loads((Path(launched.runtime_dir) / "docker-invocation.json").read_text())
    assert invocation[0] == "run"
    assert "--network" in invocation
    assert invocation[invocation.index("--network") + 1] == "none"
    assert str(project_root) not in " ".join(invocation)

    status = service.status()
    assert status.state == "running"
    assert status.container_started is True
    assert status.container_running is True

    with pytest.raises(RuntimeFailure, match="already active"):
        service.launch(approve=True)

    stopped = service.stop()
    assert stopped.state == "stopped"
    assert stopped.container_running is False
    assert service.load_run(prepared.run_id).state == "stopped"


def test_status_unknown_for_invalid_engine_inspect(tmp_path):
    project_root = copy_project(tmp_path)
    engine = write_fake_engine(tmp_path, mode="invalid_inspect")
    service = make_service(project_root, tmp_path, engine=engine)
    service.prepare(accept_eula=True)
    service.launch(approve=True)

    status = service.status()

    assert status.state == "unknown"
    assert status.container_started is True
    assert "invalid JSON" in status.message


def test_status_before_launch_and_stop_without_container(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    service.prepare(accept_eula=True)

    status = service.status()
    assert status.state == "prepared"
    assert status.container_started is False
    with pytest.raises(RuntimeFailure, match="no container"):
        service.stop()


def test_report_collects_evidence_without_claiming_launch(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    run = service.prepare(side="server", world_name="testworld", accept_eula=True)
    snapshot = Path(run.runtime_dir) / run.project_snapshot
    run_dir = snapshot / "run"
    (run_dir / "logs").mkdir(parents=True)
    (run_dir / "logs" / "latest.log").write_text(
        "Starting minecraft server version 1.20.1\n"
        "Loading 2 mods:\n"
        "\t- examplemod 1.0.0\n"
        "\t- forge 47.2.0\n"
        "Preparing start region for dimension minecraft:overworld\n"
        "Done (1.234s)! For help, type \"help\"\n",
        encoding="utf-8",
    )
    world = run_dir / "world" / "testworld"
    world.mkdir(parents=True)
    (world / "level.dat").write_bytes(b"level")
    (run_dir / "crash-reports").mkdir()
    (run_dir / "crash-reports" / "crash-test.txt").write_text(
        "Description: test crash\njava.lang.RuntimeException: boom\n",
        encoding="utf-8",
    )
    (run_dir / "screenshots").mkdir()
    (run_dir / "screenshots" / "test.png").write_bytes(b"png")

    report = service.report()

    assert report.container_started is False
    assert report.minecraft_started is True
    assert report.world.generated is True
    assert report.world.loaded is True
    assert report.world.status == "verified"
    assert {item.mod_id for item in report.loaded_mods} == {"examplemod", "forge"}
    assert len(report.crash_reports) == 1
    assert "test crash" in report.crash_reports[0].summary
    assert len(report.screenshots) == 1
    assert (Path(run.runtime_dir) / "runtime-report.json").is_file()
    assert (Path(run.runtime_dir) / "runtime-report.md").is_file()
    assert report.report_path == "runtime-report.json"


def test_report_does_not_claim_world_without_evidence(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    service.prepare(side="server", world_name="testworld", accept_eula=True)

    report = service.report()

    assert report.container_started is False
    assert report.minecraft_started is False
    assert report.world.generated is False
    assert report.world.loaded is False
    assert report.world.status == "not_found"


def test_report_after_launch_reports_container_started(tmp_path):
    project_root = copy_project(tmp_path)
    service = make_service(project_root, tmp_path, engine=write_fake_engine(tmp_path))
    service.prepare(accept_eula=True)
    service.launch(approve=True)

    report = service.report()

    assert report.container_started is True
    assert report.minecraft_started is False
