"""Typed configuration models for the control plane."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from mcai.errors import ConfigError

VALID_LOG_LEVELS = frozenset({"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"})
VALID_LOG_FORMATS = frozenset({"json", "text"})
VALID_ENVIRONMENTS = frozenset({"development", "test", "production"})

DEFAULT_DENIED_EXECUTABLES: tuple[str, ...] = (
    "bash",
    "sh",
    "zsh",
    "fish",
    "dash",
    "ksh",
    "csh",
    "tcsh",
    "sudo",
    "su",
    "doas",
    "rm",
    "rmdir",
    "dd",
    "mkfs",
    "fdisk",
    "parted",
    "shutdown",
    "reboot",
    "halt",
    "poweroff",
    "mount",
    "umount",
    "systemctl",
    "service",
    "iptables",
    "nft",
    "kill",
    "pkill",
    "killall",
    "chmod",
    "chown",
    "chgrp",
)

DEFAULT_ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TMPDIR",
    "JAVA_HOME",
    "GRADLE_USER_HOME",
)


def _clean_tuple(values: Iterable[str], field_name: str) -> tuple[str, ...]:
    if isinstance(values, str) or values is None:
        raise ConfigError(f"{field_name} must be a list of strings")
    try:
        iterator = iter(values)
    except TypeError as exc:
        raise ConfigError(f"{field_name} must be a list of strings") from exc
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in iterator:
        if not isinstance(value, str):
            raise ConfigError(f"{field_name} entries must be strings")
        value = value.strip()
        if not value:
            raise ConfigError(f"{field_name} entries must not be empty")
        if "\x00" in value:
            raise ConfigError(f"{field_name} entries must not contain NUL bytes")
        if value not in seen:
            seen.add(value)
            cleaned.append(value)
    return tuple(cleaned)


@dataclass(frozen=True)
class ExecutionPolicy:
    """Guardrails applied to every command run through the control plane."""

    allowed_executables: tuple[str, ...] = ()
    denied_executables: tuple[str, ...] = DEFAULT_DENIED_EXECUTABLES
    timeout_seconds: float = 60.0
    max_output_bytes: int = 1_000_000
    env_allowlist: tuple[str, ...] = DEFAULT_ENV_ALLOWLIST
    workspace_root: Path | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "allowed_executables",
            _clean_tuple(self.allowed_executables, "execution.allowed_executables"),
        )
        object.__setattr__(
            self,
            "denied_executables",
            _clean_tuple(self.denied_executables, "execution.denied_executables"),
        )
        object.__setattr__(
            self,
            "env_allowlist",
            _clean_tuple(self.env_allowlist, "execution.env_allowlist"),
        )
        if isinstance(self.timeout_seconds, bool) or not isinstance(
            self.timeout_seconds, (int, float)
        ):
            raise ConfigError("execution.timeout_seconds must be a number")
        if not math.isfinite(float(self.timeout_seconds)) or self.timeout_seconds <= 0:
            raise ConfigError("execution.timeout_seconds must be a positive finite number")
        if isinstance(self.max_output_bytes, bool) or not isinstance(
            self.max_output_bytes, int
        ):
            raise ConfigError("execution.max_output_bytes must be an integer")
        if self.max_output_bytes <= 0:
            raise ConfigError("execution.max_output_bytes must be positive")
        if self.workspace_root is not None:
            if not isinstance(self.workspace_root, (str, Path)):
                raise ConfigError("execution.workspace_root must be a path")
            object.__setattr__(
                self,
                "workspace_root",
                Path(self.workspace_root).expanduser(),
            )


@dataclass(frozen=True)
class Settings:
    """Resolved application settings."""

    environment: str = "development"
    log_level: str = "INFO"
    log_format: str = "json"
    execution: ExecutionPolicy = field(default_factory=ExecutionPolicy)

    def __post_init__(self) -> None:
        environment = str(self.environment).lower()
        if environment not in VALID_ENVIRONMENTS:
            raise ConfigError(
                f"environment must be one of {sorted(VALID_ENVIRONMENTS)}, got {self.environment!r}"
            )
        object.__setattr__(self, "environment", environment)

        log_level = str(self.log_level).upper()
        if log_level not in VALID_LOG_LEVELS:
            raise ConfigError(
                f"log_level must be one of {sorted(VALID_LOG_LEVELS)}, got {self.log_level!r}"
            )
        object.__setattr__(self, "log_level", log_level)

        log_format = str(self.log_format).lower()
        if log_format not in VALID_LOG_FORMATS:
            raise ConfigError(
                f"log_format must be one of {sorted(VALID_LOG_FORMATS)}, got {self.log_format!r}"
            )
        object.__setattr__(self, "log_format", log_format)

        if not isinstance(self.execution, ExecutionPolicy):
            raise ConfigError("execution must be an ExecutionPolicy instance")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the settings."""
        return {
            "environment": self.environment,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "execution": {
                "allowed_executables": list(self.execution.allowed_executables),
                "denied_executables": list(self.execution.denied_executables),
                "timeout_seconds": float(self.execution.timeout_seconds),
                "max_output_bytes": self.execution.max_output_bytes,
                "env_allowlist": list(self.execution.env_allowlist),
                "workspace_root": (
                    str(self.execution.workspace_root)
                    if self.execution.workspace_root is not None
                    else None
                ),
            },
        }
