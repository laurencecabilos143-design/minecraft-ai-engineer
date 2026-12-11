"""Typed configuration models for the control plane."""

from __future__ import annotations

import ipaddress
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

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
    "DISPLAY",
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
class EmbeddingSettings:
    """Settings for replaceable embedding providers and hybrid ranking."""

    provider: str = "local-hash"
    model: str = "local-hash-v1"
    dimensions: int = 512
    base_url: str = ""
    api_key_env: str = "MCAI_EMBEDDINGS_API_KEY"
    timeout_seconds: float = 30.0
    batch_size: int = 32
    hybrid_weight: float = 0.5
    candidate_limit: int = 60

    def __post_init__(self) -> None:
        provider = str(self.provider).strip().lower()
        if provider not in {"none", "local-hash", "openai"}:
            raise ConfigError(
                "embeddings.provider must be one of none, local-hash, openai"
            )
        object.__setattr__(self, "provider", provider)
        model = str(self.model).strip()
        if not model:
            raise ConfigError("embeddings.model must be a non-empty string")
        object.__setattr__(self, "model", model)
        dimensions = _positive_int(self.dimensions, "embeddings.dimensions")
        if not 8 <= dimensions <= 4096:
            raise ConfigError("embeddings.dimensions must be between 8 and 4096")
        object.__setattr__(self, "dimensions", dimensions)
        base_url = str(self.base_url or "").strip().rstrip("/")
        if provider == "openai":
            if not base_url:
                raise ConfigError(
                    "embeddings.base_url is required for the openai provider"
                )
            parsed = urlparse(base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ConfigError("embeddings.base_url must be an http(s) URL")
        object.__setattr__(self, "base_url", base_url)
        api_key_env = str(self.api_key_env or "").strip()
        if api_key_env and not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", api_key_env):
            raise ConfigError("embeddings.api_key_env must be an environment variable name")
        object.__setattr__(self, "api_key_env", api_key_env)
        object.__setattr__(
            self,
            "timeout_seconds",
            _positive_number(self.timeout_seconds, "embeddings.timeout_seconds"),
        )
        object.__setattr__(
            self, "batch_size", _positive_int(self.batch_size, "embeddings.batch_size")
        )
        weight = float(self.hybrid_weight)
        if not 0.0 <= weight <= 1.0:
            raise ConfigError("embeddings.hybrid_weight must be between 0 and 1")
        object.__setattr__(self, "hybrid_weight", weight)
        object.__setattr__(
            self,
            "candidate_limit",
            _positive_int(self.candidate_limit, "embeddings.candidate_limit"),
        )

    @property
    def enabled(self) -> bool:
        return self.provider != "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "dimensions": self.dimensions,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "timeout_seconds": float(self.timeout_seconds),
            "batch_size": self.batch_size,
            "hybrid_weight": float(self.hybrid_weight),
            "candidate_limit": self.candidate_limit,
        }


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
class LLMSettings:
    """Settings for replaceable chat-completion providers."""

    provider: str = "none"
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "MCAI_LLM_API_KEY"
    timeout_seconds: float = 60.0
    max_tokens: int = 1200
    temperature: float = 0.2
    max_sources: int = 8
    max_source_chars: int = 4000

    def __post_init__(self) -> None:
        provider = str(self.provider).strip().lower()
        if provider not in {"none", "openai"}:
            raise ConfigError("llm.provider must be one of none, openai")
        object.__setattr__(self, "provider", provider)
        model = str(self.model).strip()
        if not model:
            raise ConfigError("llm.model must be a non-empty string")
        object.__setattr__(self, "model", model)
        base_url = str(self.base_url or "").strip().rstrip("/")
        if provider == "openai":
            parsed = urlparse(base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ConfigError("llm.base_url must be an http(s) URL")
        object.__setattr__(self, "base_url", base_url)
        api_key_env = str(self.api_key_env or "").strip()
        if not api_key_env or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", api_key_env):
            raise ConfigError("llm.api_key_env must be an environment variable name")
        object.__setattr__(self, "api_key_env", api_key_env)
        object.__setattr__(
            self, "timeout_seconds", _positive_number(self.timeout_seconds, "llm.timeout_seconds")
        )
        object.__setattr__(
            self, "max_tokens", _positive_int(self.max_tokens, "llm.max_tokens")
        )
        temperature = float(self.temperature)
        if not 0.0 <= temperature <= 2.0:
            raise ConfigError("llm.temperature must be between 0 and 2")
        object.__setattr__(self, "temperature", temperature)
        object.__setattr__(
            self, "max_sources", _positive_int(self.max_sources, "llm.max_sources")
        )
        object.__setattr__(
            self,
            "max_source_chars",
            _positive_int(self.max_source_chars, "llm.max_source_chars"),
        )

    @property
    def enabled(self) -> bool:
        return self.provider != "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "timeout_seconds": float(self.timeout_seconds),
            "max_tokens": self.max_tokens,
            "temperature": float(self.temperature),
            "max_sources": self.max_sources,
            "max_source_chars": self.max_source_chars,
        }


@dataclass(frozen=True)
class VisionSettings:
    """Settings for replaceable image-capable vision providers."""

    provider: str = "none"
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "MCAI_VISION_API_KEY"
    timeout_seconds: float = 90.0
    max_tokens: int = 1600
    temperature: float = 0.1
    max_images: int = 4
    max_image_bytes: int = 12_000_000
    max_image_pixels: int = 20_000_000
    min_image_dimension: int = 16
    max_prompt_chars: int = 4000
    report_root: Path = Path("data/vision")

    def __post_init__(self) -> None:
        provider = str(self.provider).strip().lower()
        if provider not in {"none", "openai"}:
            raise ConfigError("vision.provider must be one of none, openai")
        object.__setattr__(self, "provider", provider)
        model = str(self.model).strip()
        if not model:
            raise ConfigError("vision.model must be a non-empty string")
        object.__setattr__(self, "model", model)
        base_url = str(self.base_url or "").strip().rstrip("/")
        if provider == "openai":
            parsed = urlparse(base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ConfigError("vision.base_url must be an http(s) URL")
        object.__setattr__(self, "base_url", base_url)
        api_key_env = str(self.api_key_env or "").strip()
        if not api_key_env or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", api_key_env):
            raise ConfigError("vision.api_key_env must be an environment variable name")
        object.__setattr__(self, "api_key_env", api_key_env)
        object.__setattr__(
            self,
            "timeout_seconds",
            _positive_number(self.timeout_seconds, "vision.timeout_seconds"),
        )
        object.__setattr__(
            self, "max_tokens", _positive_int(self.max_tokens, "vision.max_tokens")
        )
        temperature = float(self.temperature)
        if not 0.0 <= temperature <= 2.0:
            raise ConfigError("vision.temperature must be between 0 and 2")
        object.__setattr__(self, "temperature", temperature)
        object.__setattr__(
            self, "max_images", _positive_int(self.max_images, "vision.max_images")
        )
        object.__setattr__(
            self,
            "max_image_bytes",
            _positive_int(self.max_image_bytes, "vision.max_image_bytes"),
        )
        object.__setattr__(
            self,
            "max_image_pixels",
            _positive_int(self.max_image_pixels, "vision.max_image_pixels"),
        )
        object.__setattr__(
            self,
            "min_image_dimension",
            _positive_int(self.min_image_dimension, "vision.min_image_dimension"),
        )
        object.__setattr__(
            self,
            "max_prompt_chars",
            _positive_int(self.max_prompt_chars, "vision.max_prompt_chars"),
        )
        object.__setattr__(
            self, "report_root", _as_path(self.report_root, "vision.report_root")
        )

    @property
    def enabled(self) -> bool:
        return self.provider != "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "timeout_seconds": float(self.timeout_seconds),
            "max_tokens": self.max_tokens,
            "temperature": float(self.temperature),
            "max_images": self.max_images,
            "max_image_bytes": self.max_image_bytes,
            "max_image_pixels": self.max_image_pixels,
            "min_image_dimension": self.min_image_dimension,
            "max_prompt_chars": self.max_prompt_chars,
            "report_root": str(self.report_root),
        }


@dataclass(frozen=True)
class RuntimeSettings:
    """Settings for isolated Minecraft runtime execution."""

    backend: str = "container"
    container_engine: str = "auto"
    image_client: str = ""
    image_server: str = ""
    runtime_root: Path = Path("data/runtime")
    memory_limit: str = "4g"
    cpu_limit: float = 2.0
    pids_limit: int = 256
    network: str = "none"
    launch_timeout_seconds: float = 900.0
    shutdown_grace_seconds: int = 30
    screenshots: bool = True
    allow_host_execution: bool = False
    display: str = ""
    capture_screenshots: bool = False
    capture_start_delay_seconds: float = 15.0
    capture_timeout_seconds: float = 90.0
    capture_interval_seconds: float = 5.0
    max_screenshots: int = 3

    def __post_init__(self) -> None:
        backend = str(self.backend).strip().lower()
        if backend not in {"container", "host"}:
            raise ConfigError("runtime.backend must be container or host")
        object.__setattr__(self, "backend", backend)
        engine = str(self.container_engine).strip().lower()
        if engine not in {"auto", "docker", "podman"}:
            raise ConfigError("runtime.container_engine must be auto, docker, or podman")
        object.__setattr__(self, "container_engine", engine)
        for field_name in ("image_client", "image_server"):
            value = str(getattr(self, field_name) or "").strip()
            if "\x00" in value:
                raise ConfigError(f"runtime.{field_name} must not contain NUL bytes")
            object.__setattr__(self, field_name, value)
        object.__setattr__(
            self, "runtime_root", _as_path(self.runtime_root, "runtime.runtime_root")
        )
        memory = str(self.memory_limit).strip().lower()
        if not re.fullmatch(r"[1-9][0-9]*(?:[bkmg])?", memory):
            raise ConfigError(
                "runtime.memory_limit must be a positive Docker memory value such as 4g"
            )
        object.__setattr__(self, "memory_limit", memory)
        cpu = float(self.cpu_limit)
        if not math.isfinite(cpu) or cpu <= 0:
            raise ConfigError("runtime.cpu_limit must be a positive finite number")
        object.__setattr__(self, "cpu_limit", cpu)
        object.__setattr__(
            self, "pids_limit", _positive_int(self.pids_limit, "runtime.pids_limit")
        )
        network = str(self.network).strip().lower()
        if network != "none":
            raise ConfigError("runtime.network must be 'none' for isolation")
        object.__setattr__(self, "network", network)
        object.__setattr__(
            self,
            "launch_timeout_seconds",
            _positive_number(
                self.launch_timeout_seconds, "runtime.launch_timeout_seconds"
            ),
        )
        object.__setattr__(
            self,
            "shutdown_grace_seconds",
            _positive_int(
                self.shutdown_grace_seconds, "runtime.shutdown_grace_seconds"
            ),
        )
        if not isinstance(self.screenshots, bool):
            raise ConfigError("runtime.screenshots must be a boolean")
        for field_name in ("allow_host_execution", "capture_screenshots"):
            if not isinstance(getattr(self, field_name), bool):
                raise ConfigError(f"runtime.{field_name} must be a boolean")
        display = str(self.display or "").strip()
        if "\x00" in display or (display and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", display)):
            raise ConfigError("runtime.display must be a safe X11 DISPLAY value")
        object.__setattr__(self, "display", display)
        for field_name in (
            "capture_start_delay_seconds",
            "capture_timeout_seconds",
            "capture_interval_seconds",
        ):
            object.__setattr__(
                self,
                field_name,
                _positive_number(getattr(self, field_name), f"runtime.{field_name}"),
            )
        object.__setattr__(
            self,
            "max_screenshots",
            _positive_int(self.max_screenshots, "runtime.max_screenshots"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "container_engine": self.container_engine,
            "image_client": self.image_client,
            "image_server": self.image_server,
            "runtime_root": str(self.runtime_root),
            "memory_limit": self.memory_limit,
            "cpu_limit": float(self.cpu_limit),
            "pids_limit": self.pids_limit,
            "network": self.network,
            "launch_timeout_seconds": float(self.launch_timeout_seconds),
            "shutdown_grace_seconds": self.shutdown_grace_seconds,
            "screenshots": self.screenshots,
            "allow_host_execution": self.allow_host_execution,
            "display": self.display,
            "capture_screenshots": self.capture_screenshots,
            "capture_start_delay_seconds": float(self.capture_start_delay_seconds),
            "capture_timeout_seconds": float(self.capture_timeout_seconds),
            "capture_interval_seconds": float(self.capture_interval_seconds),
            "max_screenshots": self.max_screenshots,
        }


@dataclass(frozen=True)
class ImprovementSettings:
    """Bounded autonomous improvement settings."""

    max_iterations: int = 3
    timeout_seconds: float = 1800.0
    max_changed_files: int = 8
    max_change_bytes: int = 500_000
    max_context_chars: int = 30_000
    max_affected_files: int = 20
    allow_build_file_changes: bool = False
    research_limit: int = 5
    history_limit: int = 10
    experiment_root: Path = Path(".mcai/improve")

    def __post_init__(self) -> None:
        iterations = _positive_int(self.max_iterations, "improve.max_iterations")
        if iterations > 20:
            raise ConfigError("improve.max_iterations must not exceed 20")
        object.__setattr__(self, "max_iterations", iterations)
        object.__setattr__(
            self,
            "timeout_seconds",
            _positive_number(self.timeout_seconds, "improve.timeout_seconds"),
        )
        for field_name in (
            "max_changed_files",
            "max_change_bytes",
            "max_context_chars",
            "max_affected_files",
            "research_limit",
            "history_limit",
        ):
            object.__setattr__(
                self,
                field_name,
                _positive_int(getattr(self, field_name), f"improve.{field_name}"),
            )
        if not isinstance(self.allow_build_file_changes, bool):
            raise ConfigError("improve.allow_build_file_changes must be a boolean")
        object.__setattr__(
            self,
            "experiment_root",
            _as_path(self.experiment_root, "improve.experiment_root"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_iterations": self.max_iterations,
            "timeout_seconds": float(self.timeout_seconds),
            "max_changed_files": self.max_changed_files,
            "max_change_bytes": self.max_change_bytes,
            "max_context_chars": self.max_context_chars,
            "max_affected_files": self.max_affected_files,
            "allow_build_file_changes": self.allow_build_file_changes,
            "research_limit": self.research_limit,
            "history_limit": self.history_limit,
            "experiment_root": str(self.experiment_root),
        }


@dataclass(frozen=True)
class MobileSettings:
    """Security and lifecycle settings for the local mobile control server."""

    host: str = "127.0.0.1"
    port: int = 8765
    allow_lan: bool = False
    allowed_origins: tuple[str, ...] = ()
    auth_token_env: str = "MCAI_MOBILE_TOKEN"
    session_ttl_seconds: int = 3600
    secure_cookie: bool = False
    request_body_limit: int = 65_536
    rate_limit_per_minute: int = 120
    login_rate_limit_per_minute: int = 10
    max_queued_tasks: int = 20
    task_history_limit: int = 50
    task_timeout_seconds: float = 1800.0
    project_root: Path = Path(".")
    state_root: Path = Path(".mcai/mobile")

    def __post_init__(self) -> None:
        if not isinstance(self.allow_lan, bool):
            raise ConfigError("mobile.allow_lan must be a boolean")
        if not isinstance(self.secure_cookie, bool):
            raise ConfigError("mobile.secure_cookie must be a boolean")

        host = str(self.host).strip()
        if not host or any(char.isspace() or ord(char) < 32 for char in host):
            raise ConfigError("mobile.host must be a non-empty IP address")
        try:
            address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ConfigError("mobile.host must be a valid IP address") from exc
        if not self.allow_lan and not address.is_loopback:
            raise ConfigError(
                "mobile.host must be loopback unless mobile.allow_lan is true"
            )
        if self.allow_lan and address.is_unspecified and not self.allowed_origins:
            raise ConfigError(
                "mobile.allowed_origins is required when binding a wildcard LAN address"
            )
        object.__setattr__(self, "host", host)

        port = _positive_int(self.port, "mobile.port")
        if port > 65_535:
            raise ConfigError("mobile.port must not exceed 65535")
        object.__setattr__(self, "port", port)

        token_env = str(self.auth_token_env).strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env):
            raise ConfigError(
                "mobile.auth_token_env must be an environment variable name"
            )
        object.__setattr__(self, "auth_token_env", token_env)

        origins = _clean_tuple(self.allowed_origins, "mobile.allowed_origins")
        normalized_origins: list[str] = []
        for origin in origins:
            parsed = urlparse(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ConfigError(
                    "mobile.allowed_origins entries must be http(s) origins without "
                    "paths, credentials, queries, or fragments"
                )
            normalized = f"{parsed.scheme}://{parsed.netloc}".lower()
            if normalized not in normalized_origins:
                normalized_origins.append(normalized)
        object.__setattr__(self, "allowed_origins", tuple(normalized_origins))

        for field_name in (
            "session_ttl_seconds",
            "request_body_limit",
            "rate_limit_per_minute",
            "login_rate_limit_per_minute",
            "max_queued_tasks",
            "task_history_limit",
        ):
            object.__setattr__(
                self,
                field_name,
                _positive_int(getattr(self, field_name), f"mobile.{field_name}"),
            )
        object.__setattr__(
            self,
            "task_timeout_seconds",
            _positive_number(
                self.task_timeout_seconds, "mobile.task_timeout_seconds"
            ),
        )
        object.__setattr__(
            self, "project_root", _as_path(self.project_root, "mobile.project_root")
        )
        object.__setattr__(
            self, "state_root", _as_path(self.state_root, "mobile.state_root")
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "port": self.port,
            "allow_lan": self.allow_lan,
            "allowed_origins": list(self.allowed_origins),
            "auth_token_env": self.auth_token_env,
            "session_ttl_seconds": self.session_ttl_seconds,
            "secure_cookie": self.secure_cookie,
            "request_body_limit": self.request_body_limit,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "login_rate_limit_per_minute": self.login_rate_limit_per_minute,
            "max_queued_tasks": self.max_queued_tasks,
            "task_history_limit": self.task_history_limit,
            "task_timeout_seconds": float(self.task_timeout_seconds),
            "project_root": str(self.project_root),
            "state_root": str(self.state_root),
        }


@dataclass(frozen=True)
class Settings:
    """Resolved application settings."""

    environment: str = "development"
    log_level: str = "INFO"
    log_format: str = "json"
    execution: ExecutionPolicy = field(default_factory=ExecutionPolicy)
    knowledge: KnowledgeSettings = field(default_factory=KnowledgeSettings)
    embeddings: EmbeddingSettings = field(default_factory=EmbeddingSettings)
    llm: LLMSettings = field(default_factory=LLMSettings)
    vision: VisionSettings = field(default_factory=VisionSettings)
    runtime: RuntimeSettings = field(default_factory=RuntimeSettings)
    improve: ImprovementSettings = field(default_factory=ImprovementSettings)
    mobile: MobileSettings = field(default_factory=MobileSettings)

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
        if not isinstance(self.embeddings, EmbeddingSettings):
            raise ConfigError("embeddings must be an EmbeddingSettings instance")
        if not isinstance(self.llm, LLMSettings):
            raise ConfigError("llm must be an LLMSettings instance")
        if not isinstance(self.vision, VisionSettings):
            raise ConfigError("vision must be a VisionSettings instance")
        if not isinstance(self.runtime, RuntimeSettings):
            raise ConfigError("runtime must be a RuntimeSettings instance")
        if not isinstance(self.improve, ImprovementSettings):
            raise ConfigError("improve must be an ImprovementSettings instance")
        if not isinstance(self.mobile, MobileSettings):
            raise ConfigError("mobile must be a MobileSettings instance")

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
            "embeddings": self.embeddings.to_dict(),
            "llm": self.llm.to_dict(),
            "vision": self.vision.to_dict(),
            "runtime": self.runtime.to_dict(),
            "improve": self.improve.to_dict(),
            "mobile": self.mobile.to_dict(),
        }
