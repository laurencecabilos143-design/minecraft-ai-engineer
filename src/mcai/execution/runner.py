"""Bounded, shell-free subprocess execution."""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from mcai.config.models import ExecutionPolicy, Settings
from mcai.errors import CommandRejected, ExecutionError
from mcai.logging.structured import get_logger

from .policy import enforce_policy

_READ_CHUNK = 65536


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a command run."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool
    stdout_truncated: bool
    stderr_truncated: bool

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def to_dict(self) -> dict[str, Any]:
        return {
            "argv": list(self.argv),
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": self.duration_seconds,
            "timed_out": self.timed_out,
            "stdout_truncated": self.stdout_truncated,
            "stderr_truncated": self.stderr_truncated,
            "succeeded": self.succeeded,
        }


def _read_bounded(stream: Any, limit: int) -> tuple[bytes, bool]:
    data = bytearray()
    truncated = False
    while True:
        chunk = stream.read(_READ_CHUNK)
        if not chunk:
            break
        if len(data) >= limit:
            truncated = True
            continue
        remaining = limit - len(data)
        data.extend(chunk[:remaining])
        if len(chunk) > remaining:
            truncated = True
    return bytes(data), truncated


class SafeCommandRunner:
    """Run commands only after policy checks, without a shell."""

    def __init__(
        self,
        policy: ExecutionPolicy,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._policy = policy
        self._logger = logger or get_logger("execution")

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        logger: logging.Logger | None = None,
    ) -> "SafeCommandRunner":
        return cls(settings.execution, logger=logger)

    @property
    def policy(self) -> ExecutionPolicy:
        return self._policy

    def run(
        self,
        argv: Sequence[str],
        *,
        cwd: str | os.PathLike[str] | None = None,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        resolved = enforce_policy(self._policy, argv, cwd=cwd, env=env)
        effective_timeout = self._resolve_timeout(timeout)

        self._logger.info(
            "command_started",
            extra={
                "executable": str(resolved.executable),
                "arg_count": len(resolved.argv),
                "cwd": str(resolved.cwd),
            },
        )
        start = time.monotonic()
        try:
            process = subprocess.Popen(
                list(resolved.argv),
                executable=str(resolved.executable),
                cwd=str(resolved.cwd),
                env=resolved.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                start_new_session=True,
            )
        except OSError as exc:
            raise ExecutionError(f"failed to start command: {exc}") from exc

        stdout_chunks: list[bytes] = []
        stderr_chunks: list[bytes] = []
        stdout_truncated = [False]
        stderr_truncated = [False]

        def read_stdout() -> None:
            data, truncated = _read_bounded(
                process.stdout, self._policy.max_output_bytes
            )
            stdout_chunks.append(data)
            stdout_truncated[0] = truncated

        def read_stderr() -> None:
            data, truncated = _read_bounded(
                process.stderr, self._policy.max_output_bytes
            )
            stderr_chunks.append(data)
            stderr_truncated[0] = truncated

        stdout_thread = threading.Thread(
            target=read_stdout, name="mcai-stdout", daemon=True
        )
        stderr_thread = threading.Thread(
            target=read_stderr, name="mcai-stderr", daemon=True
        )
        stdout_thread.start()
        stderr_thread.start()

        timed_out = False
        try:
            process.wait(timeout=effective_timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._kill(process)
            process.wait()
        finally:
            stdout_thread.join()
            stderr_thread.join()
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()

        duration = time.monotonic() - start
        stdout_bytes = stdout_chunks[0] if stdout_chunks else b""
        stderr_bytes = stderr_chunks[0] if stderr_chunks else b""
        result = CommandResult(
            argv=resolved.argv,
            returncode=process.returncode,
            stdout=stdout_bytes.decode("utf-8", errors="replace"),
            stderr=stderr_bytes.decode("utf-8", errors="replace"),
            duration_seconds=duration,
            timed_out=timed_out,
            stdout_truncated=stdout_truncated[0],
            stderr_truncated=stderr_truncated[0],
        )
        self._logger.info(
            "command_finished",
            extra={
                "executable": str(resolved.executable),
                "returncode": result.returncode,
                "duration_seconds": round(duration, 6),
                "timed_out": result.timed_out,
                "stdout_bytes": len(stdout_bytes),
                "stderr_bytes": len(stderr_bytes),
                "stdout_truncated": result.stdout_truncated,
                "stderr_truncated": result.stderr_truncated,
            },
        )
        return result

    def _resolve_timeout(self, timeout: float | None) -> float:
        if timeout is None:
            return float(self._policy.timeout_seconds)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise CommandRejected("timeout must be a number")
        value = float(timeout)
        if value <= 0:
            raise CommandRejected("timeout must be positive")
        return value

    @staticmethod
    def _kill(process: subprocess.Popen[bytes]) -> None:
        kill_signal = getattr(signal, "SIGKILL", signal.SIGTERM)
        try:
            if hasattr(os, "killpg"):
                os.killpg(os.getpgid(process.pid), kill_signal)
            else:
                process.kill()
        except ProcessLookupError:
            pass
        except Exception:
            try:
                process.kill()
            except Exception:
                pass
