"""Tests for container isolation boundaries and launch command construction."""

from __future__ import annotations

import pytest

from mcai.config import RuntimeSettings
from mcai.errors import RuntimeFailure
from mcai.runtime.isolation import (
    build_launch_command,
    build_status_command,
    build_stop_command,
    container_name,
    ensure_separate_runtime_root,
    launch_inside_command,
    validate_run_id,
)
from mcai.runtime.models import ContainerEngine, RuntimeRun


def _run(tmp_path, side: str = "server") -> RuntimeRun:
    runtime_dir = tmp_path / "runtime" / "run-1"
    runtime_dir.mkdir(parents=True)
    return RuntimeRun(
        run_id="run-1",
        project_name="example",
        project_root=str(tmp_path / "project"),
        loader="forge",
        minecraft_version="1.20.1",
        loader_version="47.2.0",
        side=side,
        world_name="mcai-test",
        seed="12345",
        image="test/server:latest",
        engine="docker",
        container_name="mcai-runtime-run-1",
        runtime_dir=str(runtime_dir),
        project_snapshot="project",
        command=("runServer",),
        state="prepared",
        created_at="2026-12-11T00:00:00Z",
        updated_at="2026-12-11T00:00:00Z",
    )


def _engine() -> ContainerEngine:
    return ContainerEngine(
        name="docker",
        path="/usr/bin/docker",
        available=True,
        reason="test",
    )


def test_server_command_is_network_isolated_and_resource_limited(tmp_path):
    run = _run(tmp_path)
    command = build_launch_command(
        _engine(),
        "test/server:latest",
        run,
        RuntimeSettings(memory_limit="3g", cpu_limit=1.5, pids_limit=99),
    )
    joined = " ".join(command)

    assert "--detach" in command
    assert "--rm" in command
    assert "--read-only" in command
    assert "timeout" in command
    assert "--kill-after=10s" in command
    assert "--network" in command
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--memory") + 1] == "3g"
    assert command[command.index("--cpus") + 1] == "1.5"
    assert command[command.index("--pids-limit") + 1] == "99"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert "no-new-privileges" in command
    assert "runServer" in command
    assert "runClient" not in command
    assert "bash" not in command
    assert "sh" not in command
    assert str(run.runtime_dir) in joined
    assert str(tmp_path / "project") not in joined
    assert "--volume" in command
    volume = command[command.index("--volume") + 1]
    assert volume == f"{run.runtime_dir}:/mcai/runtime:rw"


def test_client_command_uses_xvfb_and_run_client(tmp_path):
    run = _run(tmp_path, side="client")
    command = build_launch_command(
        _engine(), "test/client:latest", run, RuntimeSettings()
    )

    assert command[-6:] == (
        "xvfb-run",
        "-a",
        "./gradlew",
        "--offline",
        "--no-daemon",
        "runClient",
    )
    assert "MCAI_RUNTIME_SIDE=client" in command


def test_inside_command_is_fixed_and_side_validated():
    assert launch_inside_command("server") == (
        "./gradlew",
        "--offline",
        "--no-daemon",
        "runServer",
    )
    assert launch_inside_command("client")[0] == "xvfb-run"
    with pytest.raises(RuntimeFailure, match="unsupported runtime side"):
        launch_inside_command("other")


def test_runtime_root_must_be_separate_from_project(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    with pytest.raises(RuntimeFailure, match="separate"):
        ensure_separate_runtime_root(project / "runtime", project)
    with pytest.raises(RuntimeFailure, match="separate"):
        ensure_separate_runtime_root(tmp_path, project)


def test_run_id_and_container_name_validation():
    assert container_name("run-1") == "mcai-runtime-run-1"
    with pytest.raises(RuntimeFailure, match="invalid runtime run id"):
        validate_run_id("../escape")


def test_status_and_stop_commands():
    assert build_status_command(_engine(), "abc123") == (
        "/usr/bin/docker",
        "inspect",
        "--format",
        "{{json .State}}",
        "abc123",
    )
    assert build_stop_command(_engine(), "abc123", 7) == (
        "/usr/bin/docker",
        "stop",
        "--time",
        "7",
        "abc123",
    )
