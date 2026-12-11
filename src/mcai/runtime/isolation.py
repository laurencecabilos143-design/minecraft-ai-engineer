"""Container command construction and isolation boundaries for Minecraft runs."""

from __future__ import annotations

import os
import re
from pathlib import Path

from mcai.config.models import RuntimeSettings
from mcai.errors import RuntimeFailure

from .models import ContainerEngine, RuntimeRun

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def validate_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise RuntimeFailure("invalid runtime run id")
    return run_id


def container_name(run_id: str) -> str:
    return f"mcai-runtime-{validate_run_id(run_id)}"


def ensure_separate_runtime_root(runtime_root: Path, project_root: Path) -> Path:
    """Runtime artifacts must not live inside the source project (or vice versa)."""
    runtime = runtime_root.expanduser().resolve()
    project = project_root.expanduser().resolve()
    if runtime == project or runtime.is_relative_to(project) or project.is_relative_to(runtime):
        raise RuntimeFailure(
            "runtime_root must be separate from the source project; "
            f"runtime={runtime} project={project}"
        )
    return runtime


def launch_inside_command(
    side: str, timeout_seconds: float | None = None
) -> tuple[str, ...]:
    """Return the fixed in-container command; never built from model output."""
    if side == "server":
        command = ("./gradlew", "--offline", "--no-daemon", "runServer")
    elif side == "client":
        command = ("xvfb-run", "-a", "./gradlew", "--offline", "--no-daemon", "runClient")
    else:
        raise RuntimeFailure(f"unsupported runtime side: {side}")
    if timeout_seconds is not None:
        command = (
            "timeout",
            "--signal=TERM",
            "--kill-after=10s",
            f"{timeout_seconds:g}s",
            *command,
        )
    return command


def _user_argument() -> tuple[str, ...]:
    if hasattr(os, "getuid") and hasattr(os, "getgid"):
        return ("--user", f"{os.getuid()}:{os.getgid()}")
    return ()


def build_launch_command(
    engine: ContainerEngine,
    image: str,
    run: RuntimeRun,
    settings: RuntimeSettings,
) -> tuple[str, ...]:
    """Build a detached, resource-limited, network-isolated container command."""
    if not engine.available or not engine.path:
        raise RuntimeFailure(engine.reason or "container engine is unavailable")
    if not image or not image.strip():
        raise RuntimeFailure("runtime container image is not configured")
    runtime_dir = Path(run.runtime_dir).expanduser().resolve()
    if not runtime_dir.is_dir():
        raise RuntimeFailure(f"runtime directory does not exist: {runtime_dir}")

    name = container_name(run.run_id)
    command: list[str] = [
        engine.path,
        "run",
        "--detach",
        "--rm",
        "--init",
        "--read-only",
        "--name",
        name,
        "--label",
        "mcai.runtime=1",
        "--label",
        f"mcai.run_id={run.run_id}",
        "--network",
        settings.network,
        "--memory",
        settings.memory_limit,
        "--memory-swap",
        settings.memory_limit,
        "--cpus",
        str(settings.cpu_limit),
        "--pids-limit",
        str(settings.pids_limit),
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--stop-timeout",
        str(settings.shutdown_grace_seconds),
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=256m",
        "--volume",
        f"{runtime_dir}:/mcai/runtime:rw",
        "--workdir",
        "/mcai/runtime/project",
        "--env",
        "HOME=/mcai/runtime/home",
        "--env",
        "GRADLE_USER_HOME=/mcai/runtime/gradle",
        "--env",
        f"MCAI_RUNTIME_SIDE={run.side}",
        "--env",
        f"MCAI_RUNTIME_WORLD={run.world_name}",
        "--env",
        f"MCAI_RUNTIME_SEED={run.seed}",
        *_user_argument(),
        image.strip(),
        *launch_inside_command(run.side, settings.launch_timeout_seconds),
    ]
    return tuple(command)


def build_status_command(engine: ContainerEngine, container_id: str) -> tuple[str, ...]:
    if not engine.available or not engine.path:
        raise RuntimeFailure(engine.reason or "container engine is unavailable")
    if not container_id:
        raise RuntimeFailure("container id is missing")
    return (
        engine.path,
        "inspect",
        "--format",
        "{{json .State}}",
        container_id,
    )


def build_stop_command(
    engine: ContainerEngine, container_id: str, grace_seconds: int
) -> tuple[str, ...]:
    if not engine.available or not engine.path:
        raise RuntimeFailure(engine.reason or "container engine is unavailable")
    if not container_id:
        raise RuntimeFailure("container id is missing")
    return (
        engine.path,
        "stop",
        "--time",
        str(grace_seconds),
        container_id,
    )
