"""Approval-gated host process launch and lifecycle helpers.

Host execution is opt-in. Commands are still constructed by this module and
checked by the same deny-by-default execution policy used elsewhere; no shell
and no model-generated command string is accepted here.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from mcai.config import ExecutionPolicy, RuntimeSettings
from mcai.errors import CommandRejected, RuntimeFailure
from mcai.execution.policy import enforce_policy

from .models import RuntimeRun


@dataclass(frozen=True)
class HostProcess:
    """A detached host process and the log file that receives its output."""

    pid: int
    command: tuple[str, ...]
    log_path: str
    display: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "pid": self.pid,
            "command": list(self.command),
            "log_path": self.log_path,
            "display": self.display,
        }


def host_launch_command(
    snapshot: Path, side: str, settings: RuntimeSettings
) -> tuple[str, ...]:
    """Return the fixed Gradle wrapper command for a host launch."""
    if side not in {"client", "server"}:
        raise RuntimeFailure(f"unsupported runtime side: {side}")
    wrapper = snapshot / "gradlew"
    if not wrapper.is_file():
        raise RuntimeFailure(f"project Gradle wrapper is missing: {wrapper}")
    if not os.access(wrapper, os.X_OK):
        raise RuntimeFailure(f"project Gradle wrapper is not executable: {wrapper}")
    if side == "client" and not settings.display:
        raise RuntimeFailure(
            "host client launch requires runtime.display so screenshots can be captured"
        )
    task = "runClient" if side == "client" else "runServer"
    return (str(wrapper), "--offline", "--no-daemon", task)


def start_host_process(
    run: RuntimeRun,
    settings: RuntimeSettings,
    policy: ExecutionPolicy,
) -> HostProcess:
    """Start a fixed host command without a shell, after policy validation."""
    if not settings.allow_host_execution:
        raise RuntimeFailure(
            "host execution is disabled; set runtime.allow_host_execution = true"
        )
    runtime_dir = Path(run.runtime_dir).expanduser().resolve()
    snapshot = (runtime_dir / run.project_snapshot).resolve()
    if not snapshot.is_relative_to(runtime_dir):
        raise RuntimeFailure("runtime project snapshot escapes the runtime directory")
    command = host_launch_command(snapshot, run.side, settings)
    overrides: dict[str, str] = {}
    if settings.display:
        overrides["DISPLAY"] = settings.display
    try:
        resolved = enforce_policy(policy, command, cwd=snapshot, env=overrides)
    except CommandRejected as exc:
        raise RuntimeFailure(f"host launch rejected by execution policy: {exc}") from exc

    log_path = runtime_dir / "logs" / "host.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with log_path.open("ab") as handle:
            process = subprocess.Popen(
                list(resolved.argv),
                executable=str(resolved.executable),
                cwd=str(resolved.cwd),
                env=resolved.env,
                stdin=subprocess.DEVNULL,
                stdout=handle,
                stderr=subprocess.STDOUT,
                shell=False,
                start_new_session=True,
            )
    except OSError as exc:
        raise RuntimeFailure(f"failed to start host Minecraft process: {exc}") from exc
    return HostProcess(
        pid=process.pid,
        command=resolved.argv,
        log_path=str(log_path),
        display=settings.display,
    )


def _process_cmdline(pid: int) -> str:
    path = Path("/proc") / str(pid) / "cmdline"
    try:
        return path.read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace")
    except OSError as exc:
        raise RuntimeFailure(f"cannot inspect host process {pid}: {exc}") from exc


def validate_host_pid(pid: int, run: RuntimeRun) -> None:
    """Refuse to signal a PID that is not the recorded Gradle runtime process."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 1:
        raise RuntimeFailure("invalid host process id")
    cmdline = _process_cmdline(pid)
    snapshot = Path(run.runtime_dir).expanduser().resolve() / run.project_snapshot
    wrapper = str((snapshot / "gradlew").resolve())
    task = "runClient" if run.side == "client" else "runServer"
    if wrapper not in cmdline or task not in cmdline:
        raise RuntimeFailure(
            f"host process {pid} does not match the recorded runtime command"
        )


def host_process_running(pid: int | None, run: RuntimeRun) -> bool:
    if not pid:
        return False
    proc = Path("/proc") / str(pid)
    if not proc.is_dir():
        return False
    try:
        stat = (proc / "stat").read_text(encoding="utf-8")
    except OSError:
        return False
    fields = stat.rsplit(") ", 1)
    if len(fields) == 2 and fields[1].startswith("Z"):
        return False
    try:
        cmdline = (proc / "cmdline").read_bytes()
    except OSError:
        return False
    if not cmdline.strip(b"\x00"):
        return False
    validate_host_pid(pid, run)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError as exc:
        raise RuntimeFailure(f"cannot inspect host process {pid}: {exc}") from exc
    return True


def stop_host_process(
    pid: int | None, run: RuntimeRun, *, grace_seconds: float = 30.0
) -> None:
    if not pid:
        raise RuntimeFailure("runtime has no host process to stop")
    if not (Path("/proc") / str(pid)).is_dir():
        return
    validate_host_pid(pid, run)
    if not host_process_running(pid, run):
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    except OSError as exc:
        raise RuntimeFailure(f"cannot stop host process {pid}: {exc}") from exc
    deadline = time.monotonic() + max(float(grace_seconds), 0.1)
    while time.monotonic() < deadline:
        if not host_process_running(pid, run):
            return
        time.sleep(0.1)
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except ProcessLookupError:
        return
    except OSError as exc:
        raise RuntimeFailure(f"cannot kill host process {pid}: {exc}") from exc
