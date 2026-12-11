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

DEFAULT_ALLOWED_DOMAINS: tuple[str, ...] = (
    "minecraft.wiki",
    "docs.neoforged.net",
    "neoforged.net",
    "docs.minecraftforge.net",
    "minecraftforge.net",
    "docs.oracle.com",
    "docs.gradle.org",
    "github.com",
    "api.github.com",
    "raw.githubusercontent.com",
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "minecraft.net",
    "www.minecraft.net",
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


def _as_path(value: Any, field_name: str) -> Path:
    if not isinstance(value, (str, Path)):
        raise ConfigError(f"{field_name} must be a path")
    return Path(value).expanduser()


def _positive_number(value: Any, field_name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{field_name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0 or (number == 0 and not allow_zero):
        comparator = "non-negative" if allow_zero else "positive"
        raise ConfigError(f"{field_name} must be a {comparator} finite number")
    return number


def _positive_int(value: Any, field_name: str, *, allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{field_name} must be an integer")
    if value < 0 or (value == 0 and not allow_zero):
        comparator = "non-negative" if allow_zero else "positive"
        raise ConfigError(f"{field_name} must be a {comparator} integer")
    return value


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
class KnowledgeSettings:
    """Settings for the version-aware research knowledge base."""

    database_path: Path = Path("data/knowledge.db")
    cache_dir: Path = Path("data/cache")
    user_agent: str = "MinecraftAIEngineer/0.1 (+research)"
    request_timeout_seconds: float = 30.0
    request_delay_seconds: float = 1.0
    cache_ttl_seconds: int = 86400
    max_download_bytes: int = 5_000_000
    max_github_files: int = 25
    chunk_size: int = 1200
    chunk_overlap: int = 200
    allowed_domains: tuple[str, ...] = DEFAULT_ALLOWED_DOMAINS

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "database_path", _as_path(self.database_path, "knowledge.database_path")
        )
        object.__setattr__(
            self, "cache_dir", _as_path(self.cache_dir, "knowledge.cache_dir")
        )
        if not isinstance(self.user_agent, str) or not self.user_agent.strip():
            raise ConfigError("knowledge.user_agent must be a non-empty string")
        if "\n" in self.user_agent or "\r" in self.user_agent:
            raise ConfigError("knowledge.user_agent must be a single line")
        object.__setattr__(self, "user_agent", self.user_agent.strip())
        object.__setattr__(
            self,
            "request_timeout_seconds",
            _positive_number(
                self.request_timeout_seconds, "knowledge.request_timeout_seconds"
            ),
        )
        object.__setattr__(
            self,
            "request_delay_seconds",
            _positive_number(
                self.request_delay_seconds,
                "knowledge.request_delay_seconds",
                allow_zero=True,
            ),
        )
        object.__setattr__(
            self,
            "cache_ttl_seconds",
            _positive_int(
                self.cache_ttl_seconds, "knowledge.cache_ttl_seconds", allow_zero=True
            ),
        )
        object.__setattr__(
            self,
            "max_download_bytes",
            _positive_int(self.max_download_bytes, "knowledge.max_download_bytes"),
        )
        object.__setattr__(
            self,
            "max_github_files",
            _positive_int(self.max_github_files, "knowledge.max_github_files"),
        )
        object.__setattr__(
            self,
            "chunk_size",
            _positive_int(self.chunk_size, "knowledge.chunk_size"),
        )
        object.__setattr__(
            self,
            "chunk_overlap",
            _positive_int(
                self.chunk_overlap, "knowledge.chunk_overlap", allow_zero=True
            ),
        )
        if self.chunk_overlap >= self.chunk_size:
            raise ConfigError("knowledge.chunk_overlap must be smaller than chunk_size")
        domains = _clean_tuple(self.allowed_domains, "knowledge.allowed_domains")
        normalized: list[str] = []
        for domain in domains:
            lowered = domain.lower().lstrip("*.")
            if "/" in lowered or ":" in lowered or " " in lowered:
                raise ConfigError(
                    f"knowledge.allowed_domains entry must be a hostname: {domain!r}"
                )
            if lowered not in normalized:
                normalized.append(lowered)
        if not normalized:
            raise ConfigError("knowledge.allowed_domains must not be empty")
        object.__setattr__(self, "allowed_domains", tuple(normalized))

    def to_dict(self) -> dict[str, Any]:
        return {
            "database_path": str(self.database_path),
            "cache_dir": str(self.cache_dir),
            "user_agent": self.user_agent,
            "request_timeout_seconds": float(self.request_timeout_seconds),
            "request_delay_seconds": float(self.request_delay_seconds),
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "max_download_bytes": self.max_download_bytes,
            "max_github_files": self.max_github_files,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "allowed_domains": list(self.allowed_domains),
        }


@dataclass(frozen=True)
class Settings:
    """Resolved application settings."""

    environment: str = "development"
    log_level: str = "INFO"
    log_format: str = "json"
    execution: ExecutionPolicy = field(default_factory=ExecutionPolicy)
    knowledge: KnowledgeSettings = field(default_factory=KnowledgeSettings)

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
        if not isinstance(self.knowledge, KnowledgeSettings):
            raise ConfigError("knowledge must be a KnowledgeSettings instance")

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
            "knowledge": self.knowledge.to_dict(),
        }
