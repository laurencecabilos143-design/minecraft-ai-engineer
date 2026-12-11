"""CLI tests for isolated runtime commands."""

from __future__ import annotations

import json
import os
from pathlib import Path

from mcai.cli import main

from runtime_helpers import copy_project, write_fake_engine


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def write_config(tmp_path: Path) -> Path:
    config = tmp_path / "mcai.toml"
    config.write_text(
        "[execution]\n"
        'allowed_executables = ["docker"]\n'
        f'workspace_root = "{tmp_path}"\n'
        "timeout_seconds = 10\n"
        'env_allowlist = ["PATH", "HOME", "LANG"]\n'
        "\n"
        "[runtime]\n"
        f'runtime_root = "{tmp_path / "runtime"}"\n'
        'image_client = "test/client:latest"\n'
        'image_server = "test/server:latest"\n'
        'memory_limit = "2g"\n'
        "cpu_limit = 1.0\n"
        "pids_limit = 64\n"
        'network = "none"\n'
        "shutdown_grace_seconds = 2\n",
        encoding="utf-8",
    )
    return config


def _path_with_engine(tmp_path, monkeypatch) -> Path:
    engine = write_fake_engine(tmp_path)
    monkeypatch.setenv("PATH", f"{engine.parent}{os.pathsep}{os.environ.get('PATH', '')}")
    return engine


def test_runtime_inspect_json(tmp_path, monkeypatch, capsys):
    project = copy_project(tmp_path)
    _path_with_engine(tmp_path, monkeypatch)
    config = write_config(tmp_path)

    code = main(
        [
            "--config",
            str(config),
            "runtime",
            "inspect",
            "--project",
            str(project),
            "--json",
        ]
    )

    assert code == 0
    data = _json(capsys)
    assert data["loader"] == "forge"
    assert data["container_engine"]["available"] is True
    assert data["image_server"] == "test/server:latest"
    assert data["supported_target"] is True


def test_runtime_inspect_host_backend_json(tmp_path, capsys):
    project = copy_project(tmp_path)
    config = tmp_path / "host.toml"
    config.write_text(
        "[execution]\n"
        'allowed_executables = ["gradlew"]\n'
        f'workspace_root = "{tmp_path}"\n'
        "\n"
        "[runtime]\n"
        'backend = "host"\n'
        "allow_host_execution = true\n"
        'display = ":99"\n'
        f'runtime_root = "{tmp_path / "runtime"}"\n',
        encoding="utf-8",
    )

    code = main(
        [
            "--config",
            str(config),
            "runtime",
            "inspect",
            "--project",
            str(project),
            "--backend",
            "host",
            "--json",
        ]
    )

    assert code == 0
    data = _json(capsys)
    assert data["backend"] == "host"
    assert data["host_execution_allowed"] is True
    assert data["display"] == ":99"
    assert data["launch_configs"][0]["task"] == "runServer"


def test_runtime_launch_requires_approval(tmp_path, monkeypatch, capsys):
    project = copy_project(tmp_path)
    _path_with_engine(tmp_path, monkeypatch)
    config = write_config(tmp_path)

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "prepare",
                "--project",
                str(project),
                "--accept-eula",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    code = main(
        [
            "--config",
            str(config),
            "runtime",
            "launch",
            "--project",
            str(project),
        ]
    )

    assert code == 2
    assert "--approve" in capsys.readouterr().err


def test_runtime_full_cli_workflow(tmp_path, monkeypatch, capsys):
    project = copy_project(tmp_path)
    _path_with_engine(tmp_path, monkeypatch)
    config = write_config(tmp_path)

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "prepare",
                "--project",
                str(project),
                "--world",
                "cli-world",
                "--seed",
                "42",
                "--accept-eula",
                "--json",
            ]
        )
        == 0
    )
    prepared = _json(capsys)
    assert prepared["state"] == "prepared"
    assert prepared["world_name"] == "cli-world"

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "launch",
                "--project",
                str(project),
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    launched = _json(capsys)
    assert launched["state"] == "container_started"
    assert launched["container_id"] == "a" * 64

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "status",
                "--project",
                str(project),
                "--json",
            ]
        )
        == 0
    )
    status = _json(capsys)
    assert status["state"] == "running"
    assert status["container_running"] is True

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "stop",
                "--project",
                str(project),
                "--json",
            ]
        )
        == 0
    )
    stopped = _json(capsys)
    assert stopped["state"] == "stopped"

    assert (
        main(
            [
                "--config",
                str(config),
                "runtime",
                "report",
                "--project",
                str(project),
                "--json",
            ]
        )
        == 0
    )
    report = _json(capsys)
    assert report["container_started"] is True
    assert report["minecraft_started"] is False
    assert report["world"]["generated"] is False
    assert report["report_path"] == "runtime-report.json"


def test_runtime_report_without_runs_is_an_error(tmp_path, monkeypatch, capsys):
    project = copy_project(tmp_path)
    _path_with_engine(tmp_path, monkeypatch)
    config = write_config(tmp_path)

    code = main(
        [
            "--config",
            str(config),
            "runtime",
            "report",
            "--project",
            str(project),
        ]
    )

    assert code == 2
    assert "no runtime runs" in capsys.readouterr().err
