"""Tests for safe Gradle execution and retained build reports."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from mcai.build.service import BuildService
from mcai.config import ExecutionPolicy, Settings
from mcai.errors import BuildError
from mcai.project.detection import inspect_project

FIXTURES = Path(__file__).parent / "fixtures"


def copy_project(tmp_path: Path, name: str = "forge_1_20_1") -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURES / name, target)
    return target


def write_wrapper(project: Path, body: str | None = None) -> Path:
    wrapper = project / "gradlew"
    wrapper.write_text(
        body
        or "#!/usr/bin/env python3\nprint('BUILD SUCCESSFUL')\nprint('args=' + ' '.join(__import__('sys').argv[1:]))\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return wrapper


def make_settings(*, timeout: float = 10.0, max_output: int = 100_000) -> Settings:
    return Settings(
        execution=ExecutionPolicy(
            allowed_executables=("gradlew", "gradle"),
            denied_executables=("sh", "bash", "rm", "sudo"),
            timeout_seconds=timeout,
            max_output_bytes=max_output,
            env_allowlist=("PATH", "HOME", "LANG", "JAVA_HOME", "GRADLE_USER_HOME"),
        )
    )


def make_service(
    project: Path,
    *,
    settings: Settings | None = None,
    env: dict[str, str] | None = None,
) -> BuildService:
    return BuildService(
        inspect_project(project),
        settings or make_settings(),
        env=env or {"PATH": os.environ.get("PATH", ""), "HOME": str(project.parent)},
    )


def test_successful_build_is_confirmed_and_reported(tmp_path):
    project = copy_project(tmp_path)
    wrapper = write_wrapper(project)
    service = make_service(project)

    report = service.run(["compileJava"])

    assert report.success is True
    assert report.gradle_confirmed is True
    assert report.returncode == 0
    assert report.tasks == ("compileJava",)
    assert report.command[0] == str(wrapper)
    assert "--no-daemon" in report.command
    assert (project / report.report_path).is_file()
    assert (project / report.stdout_path).is_file()
    assert (project / report.stderr_path).is_file()
    assert "BUILD SUCCESSFUL" in (project / report.stdout_path).read_text()
    assert service.latest_report().run_id == report.run_id


def test_failed_build_parses_java_error(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(
        project,
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "print('src/main/java/com/example/forge/ExampleForgeMod.java:4: error: cannot find symbol', file=sys.stderr)\n"
        "print('BUILD FAILED', file=sys.stderr)\n"
        "sys.exit(1)\n",
    )
    service = make_service(project)

    report = service.run(["compileJava"])

    assert report.success is False
    assert report.gradle_confirmed is False
    assert report.status == "failed"
    assert any(item.category == "java_compilation" for item in report.diagnostics)
    diagnostic = next(item for item in report.diagnostics if item.category == "java_compilation")
    assert diagnostic.file == "src/main/java/com/example/forge/ExampleForgeMod.java"
    assert diagnostic.line == 4
    assert diagnostic.source_excerpt


def test_exit_zero_without_marker_is_not_success(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(project, "#!/usr/bin/env python3\nprint('finished without a marker')\n")
    service = make_service(project)

    report = service.run(["compileJava"])

    assert report.returncode == 0
    assert report.gradle_confirmed is False
    assert report.success is False
    assert report.status == "unconfirmed"
    assert any("BUILD SUCCESSFUL" in warning for warning in report.warnings)


def test_build_timeout_is_reported(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(
        project,
        "#!/usr/bin/env python3\nimport time\ntime.sleep(5)\n",
    )
    service = make_service(project, settings=make_settings(timeout=10))

    report = service.run(["compileJava"], timeout=0.2)

    assert report.timed_out is True
    assert report.success is False
    assert report.status == "timed_out"
    assert any(item.category == "timeout" for item in report.diagnostics)
    assert report.duration_seconds < 4


def test_unlisted_task_and_clean_approval(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(project)
    service = make_service(project)

    with pytest.raises(BuildError, match="allowlist"):
        service.run(["runClient"])
    with pytest.raises(BuildError, match="--approve"):
        service.clean()

    report = service.clean(approve=True)
    assert report.success is True
    assert report.tasks == ("clean",)


def test_incompatible_java_blocks_build(tmp_path):
    project = copy_project(tmp_path, "neoforge_1_21_1")
    write_wrapper(project)
    home = tmp_path / "jdk"
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "java").write_text("", encoding="utf-8")
    (home / "release").write_text('JAVA_VERSION="17.0.10"\n', encoding="utf-8")
    service = make_service(
        project,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(tmp_path),
            "JAVA_HOME": str(home),
        },
    )

    with pytest.raises(BuildError, match="too old"):
        service.run(["compileJava"])


def test_secrets_are_redacted_in_logs_and_report(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(
        project,
        "#!/usr/bin/env python3\n"
        "print('token=supersecret')\n"
        "print('apiKey = \"super secret value\"')\n"
        "print('BUILD SUCCESSFUL')\n",
    )
    service = make_service(project)

    report = service.run(["compileJava"])

    stdout = (project / report.stdout_path).read_text()
    report_json = (project / report.report_path).read_text()
    assert "supersecret" not in stdout
    assert "super secret value" not in stdout
    assert "***REDACTED***" in stdout
    assert "supersecret" not in report_json
    assert "super secret value" not in report_json


def test_output_limit_is_reported(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(
        project,
        "#!/usr/bin/env python3\nprint('x' * 1000)\nprint('BUILD SUCCESSFUL')\n",
    )
    service = make_service(project, settings=make_settings(max_output=10))

    report = service.run(["compileJava"])

    assert report.stdout_truncated is True
    assert report.success is False
    assert any("truncated" in warning for warning in report.warnings)


def test_report_path_cannot_escape_runs_directory(tmp_path):
    project = copy_project(tmp_path)
    write_wrapper(project)
    service = make_service(project)
    service.run(["compileJava"])

    with pytest.raises(BuildError, match="inside .mcai/build/runs"):
        service.load_report("../../outside")


def test_setup_only_writes_local_metadata(tmp_path):
    project = copy_project(tmp_path)
    before = (project / "build.gradle").read_text()
    service = make_service(project)

    environment, path = service.setup()

    assert environment.minecraft_version == "1.20.1"
    assert path == project / ".mcai" / "build" / "environment.json"
    assert path.is_file()
    assert json.loads(path.read_text())["environment"]["loader"] == "forge"
    assert (project / "build.gradle").read_text() == before
