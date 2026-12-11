"""Tests for the command-line interface."""

from __future__ import annotations

import json
import sys

from mcai.cli import main

PYTHON = sys.executable


def test_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_config_show_defaults(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "show"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["environment"] == "development"
    assert data["execution"]["allowed_executables"] == []


def test_config_check_defaults(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 0
    assert "configuration OK: defaults" in capsys.readouterr().out


def test_config_check_missing_file(tmp_path, capsys):
    missing = tmp_path / "missing.toml"
    assert main(["--config", str(missing), "config", "check"]) == 2
    assert "error:" in capsys.readouterr().err


def test_run_rejected_by_default(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    code = main(["run", "--", PYTHON, "-c", "print('nope')"])
    captured = capsys.readouterr()
    assert code == 2
    assert "error:" in captured.err
    assert "nope" not in captured.out


def test_run_allowed_command(tmp_path, capsys):
    config = tmp_path / "mcai.toml"
    config.write_text(
        f'[execution]\nallowed_executables = ["{PYTHON}"]\n'
        f'workspace_root = "{tmp_path}"\ntimeout_seconds = 10\n',
        encoding="utf-8",
    )
    code = main(
        ["--config", str(config), "run", "--", PYTHON, "-c", "print('hello')"]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "hello" in captured.out


def test_run_json_output(tmp_path, capsys):
    config = tmp_path / "mcai.toml"
    config.write_text(
        f'[execution]\nallowed_executables = ["{PYTHON}"]\n'
        f'workspace_root = "{tmp_path}"\ntimeout_seconds = 10\n',
        encoding="utf-8",
    )
    code = main(
        [
            "--config",
            str(config),
            "run",
            "--json",
            "--",
            PYTHON,
            "-c",
            "print('hello')",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    data = json.loads(captured.out)
    assert data["returncode"] == 0
    assert data["stdout"].strip() == "hello"


def test_run_timeout_exit_code(tmp_path, capsys):
    config = tmp_path / "mcai.toml"
    config.write_text(
        f'[execution]\nallowed_executables = ["{PYTHON}"]\n'
        f'workspace_root = "{tmp_path}"\ntimeout_seconds = 0.2\n',
        encoding="utf-8",
    )
    code = main(
        [
            "--config",
            str(config),
            "run",
            "--",
            PYTHON,
            "-c",
            "import time; time.sleep(5)",
        ]
    )
    assert code == 124


def test_run_without_command(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["run"]) == 2
    assert "no command provided" in capsys.readouterr().err
