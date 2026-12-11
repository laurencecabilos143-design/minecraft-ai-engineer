"""Tests for safe command execution."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from mcai.config import ExecutionPolicy
from mcai.errors import CommandRejected
from mcai.execution import SafeCommandRunner

PYTHON = sys.executable


def make_runner(**overrides) -> SafeCommandRunner:
    values = {
        "allowed_executables": (PYTHON,),
        "denied_executables": ("bash", "sh", "rm", "sudo"),
        "timeout_seconds": 10.0,
        "max_output_bytes": 100_000,
        "env_allowlist": ("PATH", "HOME", "LANG"),
    }
    values.update(overrides)
    return SafeCommandRunner(ExecutionPolicy(**values))


def test_runs_allowed_command():
    result = make_runner().run([PYTHON, "-c", "print('ok')"])
    assert result.succeeded
    assert result.returncode == 0
    assert result.stdout.strip() == "ok"
    assert not result.timed_out


def test_nonzero_exit_is_reported():
    result = make_runner().run([PYTHON, "-c", "import sys; sys.exit(3)"])
    assert not result.succeeded
    assert result.returncode == 3


def test_rejects_string_command():
    with pytest.raises(CommandRejected):
        make_runner().run("echo hi")


def test_rejects_empty_command():
    with pytest.raises(CommandRejected):
        make_runner().run([])


def test_rejects_non_string_argument():
    with pytest.raises(CommandRejected):
        make_runner().run([PYTHON, "-c", "print(1)", 5])


def test_rejects_empty_argument():
    with pytest.raises(CommandRejected):
        make_runner().run([PYTHON, ""])


def test_rejects_nul_byte():
    with pytest.raises(CommandRejected):
        make_runner().run([PYTHON, "-c", "print(1)\x00"])


def test_rejects_executable_not_in_allowlist(tmp_path):
    script = tmp_path / "other.sh"
    script.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    script.chmod(0o755)
    with pytest.raises(CommandRejected, match="not in the allowlist"):
        make_runner().run([str(script)])


def test_rejects_when_allowlist_empty():
    with pytest.raises(CommandRejected, match="no executables are allowed"):
        make_runner(allowed_executables=()).run([PYTHON, "-c", "print(1)"])


def test_denylist_wins_over_allowlist():
    if shutil.which("sh") is None:
        pytest.skip("sh is not available on this platform")
    with pytest.raises(CommandRejected, match="denied"):
        make_runner(allowed_executables=("sh",), denied_executables=("sh",)).run(
            ["sh", "-c", "echo hi"]
        )


def test_rejects_missing_executable():
    with pytest.raises(CommandRejected, match="not found"):
        make_runner(allowed_executables=("definitely-not-a-real-exe",)).run(
            ["definitely-not-a-real-exe"]
        )


def test_allowlist_by_basename():
    result = make_runner(allowed_executables=(Path(PYTHON).name,)).run(
        [PYTHON, "-c", "print('basename')"]
    )
    assert result.stdout.strip() == "basename"


def test_timeout_kills_process():
    result = make_runner(timeout_seconds=0.2).run(
        [PYTHON, "-c", "import time; time.sleep(5)"]
    )
    assert result.timed_out
    assert not result.succeeded
    assert result.duration_seconds < 4


def test_invalid_timeout_override():
    with pytest.raises(CommandRejected, match="timeout must be positive"):
        make_runner().run([PYTHON, "-c", "print(1)"], timeout=0)


def test_output_is_truncated():
    result = make_runner(max_output_bytes=10).run(
        [PYTHON, "-c", "print('x' * 1000)"]
    )
    assert result.stdout_truncated
    assert len(result.stdout.encode("utf-8")) == 10


def test_env_secret_is_not_passed(monkeypatch):
    monkeypatch.setenv("MCAI_TEST_SECRET", "supersecret")
    result = make_runner(env_allowlist=("PATH", "HOME")).run(
        [
            PYTHON,
            "-c",
            "import os; print(os.environ.get('MCAI_TEST_SECRET', 'missing'))",
        ]
    )
    assert result.stdout.strip() == "missing"


def test_allowed_env_is_passed(monkeypatch):
    monkeypatch.setenv("MCAI_TEST_ALLOWED", "yes")
    result = make_runner(env_allowlist=("PATH", "MCAI_TEST_ALLOWED")).run(
        [
            PYTHON,
            "-c",
            "import os; print(os.environ.get('MCAI_TEST_ALLOWED', 'missing'))",
        ]
    )
    assert result.stdout.strip() == "yes"


def test_env_override_must_be_allowlisted():
    with pytest.raises(CommandRejected, match="not allowed"):
        make_runner(env_allowlist=("PATH",)).run(
            [PYTHON, "-c", "print(1)"], env={"NOT_ALLOWED": "x"}
        )


def test_cwd_is_confined_to_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    runner = make_runner(workspace_root=workspace)

    result = runner.run(
        [PYTHON, "-c", "import os; print(os.getcwd())"], cwd=workspace
    )
    assert Path(result.stdout.strip()).resolve() == workspace.resolve()

    with pytest.raises(CommandRejected, match="outside the workspace root"):
        runner.run([PYTHON, "-c", "print(1)"], cwd=outside)


def test_no_shell_interpretation():
    result = make_runner().run(
        [PYTHON, "-c", "import sys; print(sys.argv[1])", "a; echo hacked"]
    )
    assert result.stdout.strip() == "a; echo hacked"


def test_result_to_dict():
    result = make_runner().run([PYTHON, "-c", "print('ok')"])
    data = result.to_dict()
    assert data["returncode"] == 0
    assert data["succeeded"] is True
    assert data["stdout"].strip() == "ok"
    assert data["argv"][0] == PYTHON


def test_bare_name_does_not_resolve_to_cwd(tmp_path, monkeypatch):
    name = Path(PYTHON).name
    if shutil.which(name) is None:
        pytest.skip(f"{name} is not available on PATH")
    fake = tmp_path / name
    fake.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.chdir(tmp_path)

    from mcai.execution import resolve_executable

    resolved = resolve_executable(name)
    assert resolved is not None
    assert resolved != fake.resolve()
