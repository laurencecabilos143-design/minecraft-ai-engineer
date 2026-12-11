"""Shared helpers for isolated runtime tests."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from mcai.config import ExecutionPolicy, RuntimeSettings, Settings
from mcai.project.detection import inspect_project
from mcai.runtime.service import RuntimeService

FIXTURES = Path(__file__).parent / "fixtures"


def copy_project(tmp_path: Path, fixture: str = "forge_1_20_1") -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURES / fixture, target)
    wrapper = target / "gradlew"
    wrapper.write_text(
        "#!/usr/bin/env python3\nprint('BUILD SUCCESSFUL')\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return target


def write_jdk(tmp_path: Path, version: str = "17.0.10") -> Path:
    home = tmp_path / "jdk"
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "java").write_text("", encoding="utf-8")
    (home / "bin" / "javac").write_text("", encoding="utf-8")
    (home / "release").write_text(f'JAVA_VERSION="{version}"\n', encoding="utf-8")
    return home


def write_fake_engine(tmp_path: Path, *, mode: str = "success") -> Path:
    script = tmp_path / "bin" / "docker"
    script.parent.mkdir(parents=True, exist_ok=True)
    if mode == "failure":
        body = (
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "with open(os.path.join(os.getcwd(), 'docker-invocation.json'), 'w') as handle:\n"
            "    json.dump(args, handle)\n"
            "print('simulated container failure', file=sys.stderr)\n"
            "sys.exit(1)\n"
        )
    elif mode == "timeout":
        body = (
            "import json, os, sys, time\n"
            "args = sys.argv[1:]\n"
            "with open(os.path.join(os.getcwd(), 'docker-invocation.json'), 'w') as handle:\n"
            "    json.dump(args, handle)\n"
            "time.sleep(5)\n"
        )
    elif mode == "invalid_inspect":
        body = (
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "with open(os.path.join(os.getcwd(), 'docker-invocation.json'), 'w') as handle:\n"
            "    json.dump(args, handle)\n"
            "if args and args[0] == 'run':\n"
            "    print('a' * 64)\n"
            "else:\n"
            "    print('not-json')\n"
        )
    else:
        body = (
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "with open(os.path.join(os.getcwd(), 'docker-invocation.json'), 'w') as handle:\n"
            "    json.dump(args, handle)\n"
            "command = args[0] if args else ''\n"
            "if command == 'run':\n"
            "    print('a' * 64)\n"
            "elif command == 'inspect':\n"
            "    print(json.dumps({'Status': 'running', 'Running': True, 'ExitCode': 0, "
            "'StartedAt': '2026-12-11T00:00:00Z', 'FinishedAt': '0001-01-01T00:00:00Z', "
            "'OOMKilled': False, 'Error': ''}))\n"
            "elif command == 'stop':\n"
            "    print(args[-1])\n"
        )
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    script.chmod(0o755)
    return script


def make_settings(
    tmp_path: Path,
    *,
    engine: Path | None = None,
    runtime_root: Path | None = None,
    images: bool = True,
    timeout: float = 10.0,
    allowed_executables: tuple[str, ...] = ("docker",),
    env_allowlist: tuple[str, ...] = ("PATH", "HOME", "LANG", "JAVA_HOME", "DISPLAY"),
    runtime_overrides: dict[str, object] | None = None,
) -> Settings:
    runtime_values: dict[str, object] = {
        "runtime_root": runtime_root or (tmp_path / "runtime"),
        "image_client": "test/client:latest" if images else "",
        "image_server": "test/server:latest" if images else "",
        "memory_limit": "2g",
        "cpu_limit": 1.0,
        "pids_limit": 64,
        "network": "none",
        "shutdown_grace_seconds": 2,
    }
    runtime_values.update(runtime_overrides or {})
    return Settings(
        execution=ExecutionPolicy(
            allowed_executables=allowed_executables,
            denied_executables=("sh", "bash", "rm", "sudo"),
            timeout_seconds=timeout,
            max_output_bytes=100_000,
            env_allowlist=env_allowlist,
            workspace_root=tmp_path,
        ),
        runtime=RuntimeSettings(**runtime_values),
    )


def make_service(
    project: Path,
    tmp_path: Path,
    *,
    engine: Path | None = None,
    settings: Settings | None = None,
    java_home: Path | None = None,
    xdotool: Path | None = None,
    vision_provider: object | None = None,
) -> RuntimeService:
    selected_settings = settings or make_settings(tmp_path, engine=engine)
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path)}
    if java_home is not None:
        env["JAVA_HOME"] = str(java_home)
    engine_path = engine
    xdotool_path = xdotool

    def which(name: str) -> str | None:
        if name == "docker" and engine_path is not None:
            return str(engine_path)
        if name == "xdotool" and xdotool_path is not None:
            return str(xdotool_path)
        return None

    return RuntimeService(
        inspect_project(project),
        selected_settings,
        env=env,
        which=which,
        vision_provider=vision_provider,
    )
