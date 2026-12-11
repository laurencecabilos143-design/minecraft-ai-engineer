"""Load settings from defaults, an optional TOML file, and environment overrides."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any, Mapping

from mcai.errors import ConfigError

from .models import (
    EmbeddingSettings,
    ExecutionPolicy,
    ImprovementSettings,
    KnowledgeSettings,
    LLMSettings,
    MobileSettings,
    RuntimeSettings,
    VisionSettings,
    Settings,
)

ENV_CONFIG_PATH = "MCAI_CONFIG"
DEFAULT_CONFIG_RELATIVE_PATH = Path("config") / "mcai.toml"

_TOP_LEVEL_KEYS = frozenset(
    {
        "environment", "log_level", "log_format", "execution", "knowledge",
        "embeddings", "llm", "vision", "runtime", "improve", "mobile",
    }
)
_EXECUTION_KEYS = frozenset(
    {
        "allowed_executables",
        "denied_executables",
        "timeout_seconds",
        "max_output_bytes",
        "env_allowlist",
        "workspace_root",
    }
)
_EMBEDDING_KEYS = frozenset(
    {
        "provider",
        "model",
        "dimensions",
        "base_url",
        "api_key_env",
        "timeout_seconds",
        "batch_size",
        "hybrid_weight",
        "candidate_limit",
    }
)
_LLM_KEYS = frozenset(
    {
        "provider",
        "model",
        "base_url",
        "api_key_env",
        "timeout_seconds",
        "max_tokens",
        "temperature",
        "max_sources",
        "max_source_chars",
    }
)
_VISION_KEYS = frozenset(
    {
        "provider",
        "model",
        "base_url",
        "api_key_env",
        "timeout_seconds",
        "max_tokens",
        "temperature",
        "max_images",
        "max_image_bytes",
        "max_image_pixels",
        "min_image_dimension",
        "max_prompt_chars",
        "report_root",
    }
)
_RUNTIME_KEYS = frozenset(
    {
        "backend",
        "container_engine",
        "image_client",
        "image_server",
        "runtime_root",
        "memory_limit",
        "cpu_limit",
        "pids_limit",
        "network",
        "launch_timeout_seconds",
        "shutdown_grace_seconds",
        "screenshots",
        "allow_host_execution",
        "display",
        "capture_screenshots",
        "capture_start_delay_seconds",
        "capture_timeout_seconds",
        "capture_interval_seconds",
        "max_screenshots",
    }
)
_IMPROVE_KEYS = frozenset(
    {
        "max_iterations",
        "timeout_seconds",
        "max_changed_files",
        "max_change_bytes",
        "max_context_chars",
        "max_affected_files",
        "allow_build_file_changes",
        "research_limit",
        "history_limit",
        "experiment_root",
    }
)
_MOBILE_KEYS = frozenset(
    {
        "host",
        "port",
        "allow_lan",
        "allowed_origins",
        "auth_token_env",
        "session_ttl_seconds",
        "secure_cookie",
        "request_body_limit",
        "rate_limit_per_minute",
        "login_rate_limit_per_minute",
        "max_queued_tasks",
        "task_history_limit",
        "task_timeout_seconds",
        "project_root",
        "state_root",
    }
)
_KNOWLEDGE_KEYS = frozenset(
    {
        "database_path",
        "cache_dir",
        "user_agent",
        "request_timeout_seconds",
        "request_delay_seconds",
        "cache_ttl_seconds",
        "max_download_bytes",
        "max_github_files",
        "chunk_size",
        "chunk_overlap",
        "allowed_domains",
    }
)


def find_config_path(
    config_path: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path | None:
    """Resolve which config file will be used, if any."""
    env = os.environ if env is None else env

    if config_path is not None:
        path = Path(config_path).expanduser()
        if not path.is_file():
            raise ConfigError(f"config file not found: {path}")
        return path

    env_path = env.get(ENV_CONFIG_PATH)
    if env_path:
        path = Path(env_path).expanduser()
        if not path.is_file():
            raise ConfigError(f"config file from {ENV_CONFIG_PATH} not found: {path}")
        return path

    if DEFAULT_CONFIG_RELATIVE_PATH.is_file():
        return DEFAULT_CONFIG_RELATIVE_PATH
    return None


def load_settings(
    config_path: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Settings:
    """Load and validate settings with env vars overriding file values."""
    env = os.environ if env is None else env
    path = find_config_path(config_path, env)
    data: dict[str, Any] = _read_toml(path) if path is not None else {}
    data = _apply_env(data, env)
    return _build_settings(data)


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read config file {path}: {exc}") from exc


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name, {})
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ConfigError(f"{name} must be a table/section")
    return dict(value)


def _apply_env(data: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    result = dict(data)
    execution = _section(result, "execution")
    knowledge = _section(result, "knowledge")
    embeddings = _section(result, "embeddings")
    llm = _section(result, "llm")
    vision = _section(result, "vision")
    runtime = _section(result, "runtime")
    improve = _section(result, "improve")
    mobile = _section(result, "mobile")

    for env_name, key in (
        ("MCAI_ENVIRONMENT", "environment"),
        ("MCAI_LOG_LEVEL", "log_level"),
        ("MCAI_LOG_FORMAT", "log_format"),
    ):
        if env_name in env:
            result[key] = _require_non_empty(env_name, env[env_name])

    if "MCAI_WORKSPACE_ROOT" in env:
        execution["workspace_root"] = _require_non_empty(
            "MCAI_WORKSPACE_ROOT", env["MCAI_WORKSPACE_ROOT"]
        )
    if "MCAI_EXEC_ALLOWED" in env:
        execution["allowed_executables"] = _split_csv(env["MCAI_EXEC_ALLOWED"])
    if "MCAI_EXEC_DENIED" in env:
        execution["denied_executables"] = _split_csv(env["MCAI_EXEC_DENIED"])
    if "MCAI_EXEC_ENV_ALLOWLIST" in env:
        execution["env_allowlist"] = _split_csv(env["MCAI_EXEC_ENV_ALLOWLIST"])
    if "MCAI_EXEC_TIMEOUT" in env:
        execution["timeout_seconds"] = _parse_float(
            "MCAI_EXEC_TIMEOUT", env["MCAI_EXEC_TIMEOUT"]
        )
    if "MCAI_EXEC_MAX_OUTPUT" in env:
        execution["max_output_bytes"] = _parse_int(
            "MCAI_EXEC_MAX_OUTPUT", env["MCAI_EXEC_MAX_OUTPUT"]
        )

    if "MCAI_KNOWLEDGE_DB" in env:
        knowledge["database_path"] = _require_non_empty(
            "MCAI_KNOWLEDGE_DB", env["MCAI_KNOWLEDGE_DB"]
        )
    if "MCAI_KNOWLEDGE_CACHE_DIR" in env:
        knowledge["cache_dir"] = _require_non_empty(
            "MCAI_KNOWLEDGE_CACHE_DIR", env["MCAI_KNOWLEDGE_CACHE_DIR"]
        )
    if "MCAI_KNOWLEDGE_USER_AGENT" in env:
        knowledge["user_agent"] = _require_non_empty(
            "MCAI_KNOWLEDGE_USER_AGENT", env["MCAI_KNOWLEDGE_USER_AGENT"]
        )
    if "MCAI_KNOWLEDGE_TIMEOUT" in env:
        knowledge["request_timeout_seconds"] = _parse_float(
            "MCAI_KNOWLEDGE_TIMEOUT", env["MCAI_KNOWLEDGE_TIMEOUT"]
        )
    if "MCAI_KNOWLEDGE_DELAY" in env:
        knowledge["request_delay_seconds"] = _parse_float(
            "MCAI_KNOWLEDGE_DELAY", env["MCAI_KNOWLEDGE_DELAY"]
        )
    if "MCAI_KNOWLEDGE_CACHE_TTL" in env:
        knowledge["cache_ttl_seconds"] = _parse_int(
            "MCAI_KNOWLEDGE_CACHE_TTL", env["MCAI_KNOWLEDGE_CACHE_TTL"]
        )
    if "MCAI_KNOWLEDGE_MAX_DOWNLOAD" in env:
        knowledge["max_download_bytes"] = _parse_int(
            "MCAI_KNOWLEDGE_MAX_DOWNLOAD", env["MCAI_KNOWLEDGE_MAX_DOWNLOAD"]
        )
    if "MCAI_KNOWLEDGE_MAX_GITHUB_FILES" in env:
        knowledge["max_github_files"] = _parse_int(
            "MCAI_KNOWLEDGE_MAX_GITHUB_FILES",
            env["MCAI_KNOWLEDGE_MAX_GITHUB_FILES"],
        )
    if "MCAI_KNOWLEDGE_CHUNK_SIZE" in env:
        knowledge["chunk_size"] = _parse_int(
            "MCAI_KNOWLEDGE_CHUNK_SIZE", env["MCAI_KNOWLEDGE_CHUNK_SIZE"]
        )
    if "MCAI_KNOWLEDGE_CHUNK_OVERLAP" in env:
        knowledge["chunk_overlap"] = _parse_int(
            "MCAI_KNOWLEDGE_CHUNK_OVERLAP", env["MCAI_KNOWLEDGE_CHUNK_OVERLAP"]
        )
    if "MCAI_KNOWLEDGE_ALLOWED_DOMAINS" in env:
        knowledge["allowed_domains"] = _split_csv(
            env["MCAI_KNOWLEDGE_ALLOWED_DOMAINS"]
        )

    if "MCAI_EMBEDDINGS_PROVIDER" in env:
        embeddings["provider"] = _require_non_empty(
            "MCAI_EMBEDDINGS_PROVIDER", env["MCAI_EMBEDDINGS_PROVIDER"]
        )
    if "MCAI_EMBEDDINGS_MODEL" in env:
        embeddings["model"] = _require_non_empty(
            "MCAI_EMBEDDINGS_MODEL", env["MCAI_EMBEDDINGS_MODEL"]
        )
    if "MCAI_EMBEDDINGS_DIMENSIONS" in env:
        embeddings["dimensions"] = _parse_int(
            "MCAI_EMBEDDINGS_DIMENSIONS", env["MCAI_EMBEDDINGS_DIMENSIONS"]
        )
    if "MCAI_EMBEDDINGS_BASE_URL" in env:
        embeddings["base_url"] = _require_non_empty(
            "MCAI_EMBEDDINGS_BASE_URL", env["MCAI_EMBEDDINGS_BASE_URL"]
        )
    if "MCAI_EMBEDDINGS_API_KEY_ENV" in env:
        embeddings["api_key_env"] = _require_non_empty(
            "MCAI_EMBEDDINGS_API_KEY_ENV", env["MCAI_EMBEDDINGS_API_KEY_ENV"]
        )
    if "MCAI_EMBEDDINGS_TIMEOUT" in env:
        embeddings["timeout_seconds"] = _parse_float(
            "MCAI_EMBEDDINGS_TIMEOUT", env["MCAI_EMBEDDINGS_TIMEOUT"]
        )
    if "MCAI_EMBEDDINGS_BATCH_SIZE" in env:
        embeddings["batch_size"] = _parse_int(
            "MCAI_EMBEDDINGS_BATCH_SIZE", env["MCAI_EMBEDDINGS_BATCH_SIZE"]
        )
    if "MCAI_EMBEDDINGS_HYBRID_WEIGHT" in env:
        embeddings["hybrid_weight"] = _parse_float(
            "MCAI_EMBEDDINGS_HYBRID_WEIGHT", env["MCAI_EMBEDDINGS_HYBRID_WEIGHT"]
        )
    if "MCAI_EMBEDDINGS_CANDIDATE_LIMIT" in env:
        embeddings["candidate_limit"] = _parse_int(
            "MCAI_EMBEDDINGS_CANDIDATE_LIMIT", env["MCAI_EMBEDDINGS_CANDIDATE_LIMIT"]
        )

    if "MCAI_LLM_PROVIDER" in env:
        llm["provider"] = _require_non_empty("MCAI_LLM_PROVIDER", env["MCAI_LLM_PROVIDER"])
    if "MCAI_LLM_MODEL" in env:
        llm["model"] = _require_non_empty("MCAI_LLM_MODEL", env["MCAI_LLM_MODEL"])
    if "MCAI_LLM_BASE_URL" in env:
        llm["base_url"] = _require_non_empty("MCAI_LLM_BASE_URL", env["MCAI_LLM_BASE_URL"])
    if "MCAI_LLM_API_KEY_ENV" in env:
        llm["api_key_env"] = _require_non_empty(
            "MCAI_LLM_API_KEY_ENV", env["MCAI_LLM_API_KEY_ENV"]
        )
    if "MCAI_LLM_TIMEOUT" in env:
        llm["timeout_seconds"] = _parse_float("MCAI_LLM_TIMEOUT", env["MCAI_LLM_TIMEOUT"])
    if "MCAI_LLM_MAX_TOKENS" in env:
        llm["max_tokens"] = _parse_int("MCAI_LLM_MAX_TOKENS", env["MCAI_LLM_MAX_TOKENS"])
    if "MCAI_LLM_TEMPERATURE" in env:
        llm["temperature"] = _parse_float(
            "MCAI_LLM_TEMPERATURE", env["MCAI_LLM_TEMPERATURE"]
        )
    if "MCAI_LLM_MAX_SOURCES" in env:
        llm["max_sources"] = _parse_int(
            "MCAI_LLM_MAX_SOURCES", env["MCAI_LLM_MAX_SOURCES"]
        )
    if "MCAI_LLM_MAX_SOURCE_CHARS" in env:
        llm["max_source_chars"] = _parse_int(
            "MCAI_LLM_MAX_SOURCE_CHARS", env["MCAI_LLM_MAX_SOURCE_CHARS"]
        )

    if "MCAI_VISION_PROVIDER" in env:
        vision["provider"] = _require_non_empty(
            "MCAI_VISION_PROVIDER", env["MCAI_VISION_PROVIDER"]
        )
    if "MCAI_VISION_MODEL" in env:
        vision["model"] = _require_non_empty(
            "MCAI_VISION_MODEL", env["MCAI_VISION_MODEL"]
        )
    if "MCAI_VISION_BASE_URL" in env:
        vision["base_url"] = _require_non_empty(
            "MCAI_VISION_BASE_URL", env["MCAI_VISION_BASE_URL"]
        )
    if "MCAI_VISION_API_KEY_ENV" in env:
        vision["api_key_env"] = _require_non_empty(
            "MCAI_VISION_API_KEY_ENV", env["MCAI_VISION_API_KEY_ENV"]
        )
    if "MCAI_VISION_TIMEOUT" in env:
        vision["timeout_seconds"] = _parse_float(
            "MCAI_VISION_TIMEOUT", env["MCAI_VISION_TIMEOUT"]
        )
    if "MCAI_VISION_MAX_TOKENS" in env:
        vision["max_tokens"] = _parse_int(
            "MCAI_VISION_MAX_TOKENS", env["MCAI_VISION_MAX_TOKENS"]
        )
    if "MCAI_VISION_TEMPERATURE" in env:
        vision["temperature"] = _parse_float(
            "MCAI_VISION_TEMPERATURE", env["MCAI_VISION_TEMPERATURE"]
        )
    if "MCAI_VISION_MAX_IMAGES" in env:
        vision["max_images"] = _parse_int(
            "MCAI_VISION_MAX_IMAGES", env["MCAI_VISION_MAX_IMAGES"]
        )
    if "MCAI_VISION_MAX_IMAGE_BYTES" in env:
        vision["max_image_bytes"] = _parse_int(
            "MCAI_VISION_MAX_IMAGE_BYTES", env["MCAI_VISION_MAX_IMAGE_BYTES"]
        )
    if "MCAI_VISION_MAX_IMAGE_PIXELS" in env:
        vision["max_image_pixels"] = _parse_int(
            "MCAI_VISION_MAX_IMAGE_PIXELS", env["MCAI_VISION_MAX_IMAGE_PIXELS"]
        )
    if "MCAI_VISION_MIN_IMAGE_DIMENSION" in env:
        vision["min_image_dimension"] = _parse_int(
            "MCAI_VISION_MIN_IMAGE_DIMENSION", env["MCAI_VISION_MIN_IMAGE_DIMENSION"]
        )
    if "MCAI_VISION_MAX_PROMPT_CHARS" in env:
        vision["max_prompt_chars"] = _parse_int(
            "MCAI_VISION_MAX_PROMPT_CHARS", env["MCAI_VISION_MAX_PROMPT_CHARS"]
        )
    if "MCAI_VISION_REPORT_ROOT" in env:
        vision["report_root"] = _require_non_empty(
            "MCAI_VISION_REPORT_ROOT", env["MCAI_VISION_REPORT_ROOT"]
        )

    if "MCAI_RUNTIME_BACKEND" in env:
        runtime["backend"] = _require_non_empty(
            "MCAI_RUNTIME_BACKEND", env["MCAI_RUNTIME_BACKEND"]
        )
    if "MCAI_RUNTIME_ENGINE" in env:
        runtime["container_engine"] = _require_non_empty(
            "MCAI_RUNTIME_ENGINE", env["MCAI_RUNTIME_ENGINE"]
        )
    if "MCAI_RUNTIME_IMAGE_CLIENT" in env:
        runtime["image_client"] = env["MCAI_RUNTIME_IMAGE_CLIENT"]
    if "MCAI_RUNTIME_IMAGE_SERVER" in env:
        runtime["image_server"] = env["MCAI_RUNTIME_IMAGE_SERVER"]
    if "MCAI_RUNTIME_ROOT" in env:
        runtime["runtime_root"] = _require_non_empty(
            "MCAI_RUNTIME_ROOT", env["MCAI_RUNTIME_ROOT"]
        )
    if "MCAI_RUNTIME_MEMORY" in env:
        runtime["memory_limit"] = _require_non_empty(
            "MCAI_RUNTIME_MEMORY", env["MCAI_RUNTIME_MEMORY"]
        )
    if "MCAI_RUNTIME_CPUS" in env:
        runtime["cpu_limit"] = _parse_float(
            "MCAI_RUNTIME_CPUS", env["MCAI_RUNTIME_CPUS"]
        )
    if "MCAI_RUNTIME_PIDS" in env:
        runtime["pids_limit"] = _parse_int(
            "MCAI_RUNTIME_PIDS", env["MCAI_RUNTIME_PIDS"]
        )
    if "MCAI_RUNTIME_NETWORK" in env:
        runtime["network"] = _require_non_empty(
            "MCAI_RUNTIME_NETWORK", env["MCAI_RUNTIME_NETWORK"]
        )
    if "MCAI_RUNTIME_LAUNCH_TIMEOUT" in env:
        runtime["launch_timeout_seconds"] = _parse_float(
            "MCAI_RUNTIME_LAUNCH_TIMEOUT", env["MCAI_RUNTIME_LAUNCH_TIMEOUT"]
        )
    if "MCAI_RUNTIME_SHUTDOWN_GRACE" in env:
        runtime["shutdown_grace_seconds"] = _parse_int(
            "MCAI_RUNTIME_SHUTDOWN_GRACE", env["MCAI_RUNTIME_SHUTDOWN_GRACE"]
        )
    if "MCAI_RUNTIME_SCREENSHOTS" in env:
        runtime["screenshots"] = _parse_bool(
            "MCAI_RUNTIME_SCREENSHOTS", env["MCAI_RUNTIME_SCREENSHOTS"]
        )
    if "MCAI_RUNTIME_ALLOW_HOST" in env:
        runtime["allow_host_execution"] = _parse_bool(
            "MCAI_RUNTIME_ALLOW_HOST", env["MCAI_RUNTIME_ALLOW_HOST"]
        )
    if "MCAI_RUNTIME_DISPLAY" in env:
        runtime["display"] = env["MCAI_RUNTIME_DISPLAY"]
    if "MCAI_RUNTIME_CAPTURE" in env:
        runtime["capture_screenshots"] = _parse_bool(
            "MCAI_RUNTIME_CAPTURE", env["MCAI_RUNTIME_CAPTURE"]
        )
    if "MCAI_RUNTIME_CAPTURE_START_DELAY" in env:
        runtime["capture_start_delay_seconds"] = _parse_float(
            "MCAI_RUNTIME_CAPTURE_START_DELAY",
            env["MCAI_RUNTIME_CAPTURE_START_DELAY"],
        )
    if "MCAI_RUNTIME_CAPTURE_TIMEOUT" in env:
        runtime["capture_timeout_seconds"] = _parse_float(
            "MCAI_RUNTIME_CAPTURE_TIMEOUT", env["MCAI_RUNTIME_CAPTURE_TIMEOUT"]
        )
    if "MCAI_RUNTIME_CAPTURE_INTERVAL" in env:
        runtime["capture_interval_seconds"] = _parse_float(
            "MCAI_RUNTIME_CAPTURE_INTERVAL", env["MCAI_RUNTIME_CAPTURE_INTERVAL"]
        )
    if "MCAI_RUNTIME_MAX_SCREENSHOTS" in env:
        runtime["max_screenshots"] = _parse_int(
            "MCAI_RUNTIME_MAX_SCREENSHOTS", env["MCAI_RUNTIME_MAX_SCREENSHOTS"]
        )

    if "MCAI_IMPROVE_MAX_ITERATIONS" in env:
        improve["max_iterations"] = _parse_int(
            "MCAI_IMPROVE_MAX_ITERATIONS", env["MCAI_IMPROVE_MAX_ITERATIONS"]
        )
    if "MCAI_IMPROVE_TIMEOUT" in env:
        improve["timeout_seconds"] = _parse_float(
            "MCAI_IMPROVE_TIMEOUT", env["MCAI_IMPROVE_TIMEOUT"]
        )
    if "MCAI_IMPROVE_MAX_CHANGED_FILES" in env:
        improve["max_changed_files"] = _parse_int(
            "MCAI_IMPROVE_MAX_CHANGED_FILES", env["MCAI_IMPROVE_MAX_CHANGED_FILES"]
        )
    if "MCAI_IMPROVE_MAX_CHANGE_BYTES" in env:
        improve["max_change_bytes"] = _parse_int(
            "MCAI_IMPROVE_MAX_CHANGE_BYTES", env["MCAI_IMPROVE_MAX_CHANGE_BYTES"]
        )
    if "MCAI_IMPROVE_MAX_CONTEXT_CHARS" in env:
        improve["max_context_chars"] = _parse_int(
            "MCAI_IMPROVE_MAX_CONTEXT_CHARS", env["MCAI_IMPROVE_MAX_CONTEXT_CHARS"]
        )
    if "MCAI_IMPROVE_MAX_AFFECTED_FILES" in env:
        improve["max_affected_files"] = _parse_int(
            "MCAI_IMPROVE_MAX_AFFECTED_FILES", env["MCAI_IMPROVE_MAX_AFFECTED_FILES"]
        )
    if "MCAI_IMPROVE_ALLOW_BUILD_FILES" in env:
        improve["allow_build_file_changes"] = _parse_bool(
            "MCAI_IMPROVE_ALLOW_BUILD_FILES", env["MCAI_IMPROVE_ALLOW_BUILD_FILES"]
        )
    if "MCAI_IMPROVE_RESEARCH_LIMIT" in env:
        improve["research_limit"] = _parse_int(
            "MCAI_IMPROVE_RESEARCH_LIMIT", env["MCAI_IMPROVE_RESEARCH_LIMIT"]
        )
    if "MCAI_IMPROVE_HISTORY_LIMIT" in env:
        improve["history_limit"] = _parse_int(
            "MCAI_IMPROVE_HISTORY_LIMIT", env["MCAI_IMPROVE_HISTORY_LIMIT"]
        )
    if "MCAI_IMPROVE_EXPERIMENT_ROOT" in env:
        improve["experiment_root"] = _require_non_empty(
            "MCAI_IMPROVE_EXPERIMENT_ROOT", env["MCAI_IMPROVE_EXPERIMENT_ROOT"]
        )

    if "MCAI_MOBILE_HOST" in env:
        mobile["host"] = _require_non_empty(
            "MCAI_MOBILE_HOST", env["MCAI_MOBILE_HOST"]
        )
    if "MCAI_MOBILE_PORT" in env:
        mobile["port"] = _parse_int("MCAI_MOBILE_PORT", env["MCAI_MOBILE_PORT"])
    if "MCAI_MOBILE_ALLOW_LAN" in env:
        mobile["allow_lan"] = _parse_bool(
            "MCAI_MOBILE_ALLOW_LAN", env["MCAI_MOBILE_ALLOW_LAN"]
        )
    if "MCAI_MOBILE_ALLOWED_ORIGINS" in env:
        mobile["allowed_origins"] = _split_csv(
            env["MCAI_MOBILE_ALLOWED_ORIGINS"]
        )
    if "MCAI_MOBILE_AUTH_TOKEN_ENV" in env:
        mobile["auth_token_env"] = _require_non_empty(
            "MCAI_MOBILE_AUTH_TOKEN_ENV", env["MCAI_MOBILE_AUTH_TOKEN_ENV"]
        )
    if "MCAI_MOBILE_SESSION_TTL" in env:
        mobile["session_ttl_seconds"] = _parse_int(
            "MCAI_MOBILE_SESSION_TTL", env["MCAI_MOBILE_SESSION_TTL"]
        )
    if "MCAI_MOBILE_SECURE_COOKIE" in env:
        mobile["secure_cookie"] = _parse_bool(
            "MCAI_MOBILE_SECURE_COOKIE", env["MCAI_MOBILE_SECURE_COOKIE"]
        )
    if "MCAI_MOBILE_BODY_LIMIT" in env:
        mobile["request_body_limit"] = _parse_int(
            "MCAI_MOBILE_BODY_LIMIT", env["MCAI_MOBILE_BODY_LIMIT"]
        )
    if "MCAI_MOBILE_RATE_LIMIT" in env:
        mobile["rate_limit_per_minute"] = _parse_int(
            "MCAI_MOBILE_RATE_LIMIT", env["MCAI_MOBILE_RATE_LIMIT"]
        )
    if "MCAI_MOBILE_LOGIN_RATE_LIMIT" in env:
        mobile["login_rate_limit_per_minute"] = _parse_int(
            "MCAI_MOBILE_LOGIN_RATE_LIMIT", env["MCAI_MOBILE_LOGIN_RATE_LIMIT"]
        )
    if "MCAI_MOBILE_MAX_QUEUED_TASKS" in env:
        mobile["max_queued_tasks"] = _parse_int(
            "MCAI_MOBILE_MAX_QUEUED_TASKS", env["MCAI_MOBILE_MAX_QUEUED_TASKS"]
        )
    if "MCAI_MOBILE_TASK_HISTORY_LIMIT" in env:
        mobile["task_history_limit"] = _parse_int(
            "MCAI_MOBILE_TASK_HISTORY_LIMIT", env["MCAI_MOBILE_TASK_HISTORY_LIMIT"]
        )
    if "MCAI_MOBILE_TASK_TIMEOUT" in env:
        mobile["task_timeout_seconds"] = _parse_float(
            "MCAI_MOBILE_TASK_TIMEOUT", env["MCAI_MOBILE_TASK_TIMEOUT"]
        )
    if "MCAI_MOBILE_PROJECT_ROOT" in env:
        mobile["project_root"] = _require_non_empty(
            "MCAI_MOBILE_PROJECT_ROOT", env["MCAI_MOBILE_PROJECT_ROOT"]
        )
    if "MCAI_MOBILE_STATE_ROOT" in env:
        mobile["state_root"] = _require_non_empty(
            "MCAI_MOBILE_STATE_ROOT", env["MCAI_MOBILE_STATE_ROOT"]
        )

    result["execution"] = execution
    result["runtime"] = runtime
    result["knowledge"] = knowledge
    result["embeddings"] = embeddings
    result["llm"] = llm
    result["vision"] = vision
    result["improve"] = improve
    result["mobile"] = mobile
    return result


def _build_settings(data: dict[str, Any]) -> Settings:
    if not isinstance(data, dict):
        raise ConfigError("config root must be a table")

    unknown = set(data) - _TOP_LEVEL_KEYS
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(sorted(unknown))}")

    execution_raw = _section(data, "execution")
    unknown_execution = set(execution_raw) - _EXECUTION_KEYS
    if unknown_execution:
        raise ConfigError(
            "unknown execution config keys: " + ", ".join(sorted(unknown_execution))
        )

    embeddings_raw = _section(data, "embeddings")
    unknown_embeddings = set(embeddings_raw) - _EMBEDDING_KEYS
    if unknown_embeddings:
        raise ConfigError(
            "unknown embeddings config keys: " + ", ".join(sorted(unknown_embeddings))
        )

    knowledge_raw = _section(data, "knowledge")
    unknown_knowledge = set(knowledge_raw) - _KNOWLEDGE_KEYS
    if unknown_knowledge:
        raise ConfigError(
            "unknown knowledge config keys: " + ", ".join(sorted(unknown_knowledge))
        )

    llm_raw = _section(data, "llm")
    unknown_llm = set(llm_raw) - _LLM_KEYS
    if unknown_llm:
        raise ConfigError("unknown llm config keys: " + ", ".join(sorted(unknown_llm)))

    vision_raw = _section(data, "vision")
    unknown_vision = set(vision_raw) - _VISION_KEYS
    if unknown_vision:
        raise ConfigError(
            "unknown vision config keys: " + ", ".join(sorted(unknown_vision))
        )

    runtime_raw = _section(data, "runtime")
    unknown_runtime = set(runtime_raw) - _RUNTIME_KEYS
    if unknown_runtime:
        raise ConfigError(
            "unknown runtime config keys: " + ", ".join(sorted(unknown_runtime))
        )

    improve_raw = _section(data, "improve")
    unknown_improve = set(improve_raw) - _IMPROVE_KEYS
    if unknown_improve:
        raise ConfigError(
            "unknown improve config keys: " + ", ".join(sorted(unknown_improve))
        )

    mobile_raw = _section(data, "mobile")
    unknown_mobile = set(mobile_raw) - _MOBILE_KEYS
    if unknown_mobile:
        raise ConfigError(
            "unknown mobile config keys: " + ", ".join(sorted(unknown_mobile))
        )

    execution = ExecutionPolicy(
        allowed_executables=_as_str_tuple(
            execution_raw.get("allowed_executables", ()),
            "execution.allowed_executables",
        ),
        denied_executables=_as_str_tuple(
            execution_raw.get("denied_executables", ExecutionPolicy().denied_executables),
            "execution.denied_executables",
        ),
        timeout_seconds=_as_float(
            execution_raw.get("timeout_seconds", 60.0),
            "execution.timeout_seconds",
        ),
        max_output_bytes=_as_int(
            execution_raw.get("max_output_bytes", 1_000_000),
            "execution.max_output_bytes",
        ),
        env_allowlist=_as_str_tuple(
            execution_raw.get("env_allowlist", ExecutionPolicy().env_allowlist),
            "execution.env_allowlist",
        ),
        workspace_root=_as_optional_path(
            execution_raw.get("workspace_root"),
            "execution.workspace_root",
        ),
    )

    knowledge = KnowledgeSettings(
        database_path=_as_path(
            knowledge_raw.get("database_path", "data/knowledge.db"),
            "knowledge.database_path",
        ),
        cache_dir=_as_path(
            knowledge_raw.get("cache_dir", "data/cache"),
            "knowledge.cache_dir",
        ),
        user_agent=_as_str(
            knowledge_raw.get("user_agent", "MinecraftAIEngineer/0.1 (+research)"),
            "knowledge.user_agent",
        ),
        request_timeout_seconds=_as_float(
            knowledge_raw.get("request_timeout_seconds", 30.0),
            "knowledge.request_timeout_seconds",
        ),
        request_delay_seconds=_as_float(
            knowledge_raw.get("request_delay_seconds", 1.0),
            "knowledge.request_delay_seconds",
        ),
        cache_ttl_seconds=_as_int(
            knowledge_raw.get("cache_ttl_seconds", 86400),
            "knowledge.cache_ttl_seconds",
        ),
        max_download_bytes=_as_int(
            knowledge_raw.get("max_download_bytes", 5_000_000),
            "knowledge.max_download_bytes",
        ),
        max_github_files=_as_int(
            knowledge_raw.get("max_github_files", 25),
            "knowledge.max_github_files",
        ),
        chunk_size=_as_int(
            knowledge_raw.get("chunk_size", 1200),
            "knowledge.chunk_size",
        ),
        chunk_overlap=_as_int(
            knowledge_raw.get("chunk_overlap", 200),
            "knowledge.chunk_overlap",
        ),
        allowed_domains=_as_str_tuple(
            knowledge_raw.get(
                "allowed_domains", KnowledgeSettings().allowed_domains
            ),
            "knowledge.allowed_domains",
        ),
    )

    embeddings = EmbeddingSettings(
        provider=_as_str(
            embeddings_raw.get("provider", "local-hash"), "embeddings.provider"
        ),
        model=_as_str(
            embeddings_raw.get("model", "local-hash-v1"), "embeddings.model"
        ),
        dimensions=_as_int(
            embeddings_raw.get("dimensions", 512), "embeddings.dimensions"
        ),
        base_url=_as_str(embeddings_raw.get("base_url", ""), "embeddings.base_url"),
        api_key_env=_as_str(
            embeddings_raw.get("api_key_env", "MCAI_EMBEDDINGS_API_KEY"),
            "embeddings.api_key_env",
        ),
        timeout_seconds=_as_float(
            embeddings_raw.get("timeout_seconds", 30.0),
            "embeddings.timeout_seconds",
        ),
        batch_size=_as_int(
            embeddings_raw.get("batch_size", 32), "embeddings.batch_size"
        ),
        hybrid_weight=_as_float(
            embeddings_raw.get("hybrid_weight", 0.5), "embeddings.hybrid_weight"
        ),
        candidate_limit=_as_int(
            embeddings_raw.get("candidate_limit", 60), "embeddings.candidate_limit"
        ),
    )

    llm = LLMSettings(
        provider=_as_str(llm_raw.get("provider", "none"), "llm.provider"),
        model=_as_str(llm_raw.get("model", "gpt-4o-mini"), "llm.model"),
        base_url=_as_str(
            llm_raw.get("base_url", "https://api.openai.com/v1"), "llm.base_url"
        ),
        api_key_env=_as_str(
            llm_raw.get("api_key_env", "MCAI_LLM_API_KEY"), "llm.api_key_env"
        ),
        timeout_seconds=_as_float(
            llm_raw.get("timeout_seconds", 60.0), "llm.timeout_seconds"
        ),
        max_tokens=_as_int(llm_raw.get("max_tokens", 1200), "llm.max_tokens"),
        temperature=_as_float(
            llm_raw.get("temperature", 0.2), "llm.temperature"
        ),
        max_sources=_as_int(llm_raw.get("max_sources", 8), "llm.max_sources"),
        max_source_chars=_as_int(
            llm_raw.get("max_source_chars", 4000), "llm.max_source_chars"
        ),
    )

    vision = VisionSettings(
        provider=_as_str(vision_raw.get("provider", "none"), "vision.provider"),
        model=_as_str(vision_raw.get("model", "gpt-4o-mini"), "vision.model"),
        base_url=_as_str(
            vision_raw.get("base_url", "https://api.openai.com/v1"),
            "vision.base_url",
        ),
        api_key_env=_as_str(
            vision_raw.get("api_key_env", "MCAI_VISION_API_KEY"),
            "vision.api_key_env",
        ),
        timeout_seconds=_as_float(
            vision_raw.get("timeout_seconds", 90.0), "vision.timeout_seconds"
        ),
        max_tokens=_as_int(
            vision_raw.get("max_tokens", 1600), "vision.max_tokens"
        ),
        temperature=_as_float(
            vision_raw.get("temperature", 0.1), "vision.temperature"
        ),
        max_images=_as_int(
            vision_raw.get("max_images", 4), "vision.max_images"
        ),
        max_image_bytes=_as_int(
            vision_raw.get("max_image_bytes", 12_000_000),
            "vision.max_image_bytes",
        ),
        max_image_pixels=_as_int(
            vision_raw.get("max_image_pixels", 20_000_000),
            "vision.max_image_pixels",
        ),
        min_image_dimension=_as_int(
            vision_raw.get("min_image_dimension", 16),
            "vision.min_image_dimension",
        ),
        max_prompt_chars=_as_int(
            vision_raw.get("max_prompt_chars", 4000), "vision.max_prompt_chars"
        ),
        report_root=_as_path(
            vision_raw.get("report_root", "data/vision"), "vision.report_root"
        ),
    )

    runtime = RuntimeSettings(
        backend=_as_str(runtime_raw.get("backend", "container"), "runtime.backend"),
        container_engine=_as_str(
            runtime_raw.get("container_engine", "auto"), "runtime.container_engine"
        ),
        image_client=_as_str(
            runtime_raw.get("image_client", ""), "runtime.image_client"
        ),
        image_server=_as_str(
            runtime_raw.get("image_server", ""), "runtime.image_server"
        ),
        runtime_root=_as_path(
            runtime_raw.get("runtime_root", "data/runtime"), "runtime.runtime_root"
        ),
        memory_limit=_as_str(
            runtime_raw.get("memory_limit", "4g"), "runtime.memory_limit"
        ),
        cpu_limit=_as_float(runtime_raw.get("cpu_limit", 2.0), "runtime.cpu_limit"),
        pids_limit=_as_int(runtime_raw.get("pids_limit", 256), "runtime.pids_limit"),
        network=_as_str(runtime_raw.get("network", "none"), "runtime.network"),
        launch_timeout_seconds=_as_float(
            runtime_raw.get("launch_timeout_seconds", 900.0),
            "runtime.launch_timeout_seconds",
        ),
        shutdown_grace_seconds=_as_int(
            runtime_raw.get("shutdown_grace_seconds", 30),
            "runtime.shutdown_grace_seconds",
        ),
        screenshots=_as_bool(
            runtime_raw.get("screenshots", True), "runtime.screenshots"
        ),
        allow_host_execution=_as_bool(
            runtime_raw.get("allow_host_execution", False),
            "runtime.allow_host_execution",
        ),
        display=_as_str(runtime_raw.get("display", ""), "runtime.display"),
        capture_screenshots=_as_bool(
            runtime_raw.get("capture_screenshots", False),
            "runtime.capture_screenshots",
        ),
        capture_start_delay_seconds=_as_float(
            runtime_raw.get("capture_start_delay_seconds", 15.0),
            "runtime.capture_start_delay_seconds",
        ),
        capture_timeout_seconds=_as_float(
            runtime_raw.get("capture_timeout_seconds", 90.0),
            "runtime.capture_timeout_seconds",
        ),
        capture_interval_seconds=_as_float(
            runtime_raw.get("capture_interval_seconds", 5.0),
            "runtime.capture_interval_seconds",
        ),
        max_screenshots=_as_int(
            runtime_raw.get("max_screenshots", 3), "runtime.max_screenshots"
        ),
    )

    improve = ImprovementSettings(
        max_iterations=_as_int(
            improve_raw.get("max_iterations", 3), "improve.max_iterations"
        ),
        timeout_seconds=_as_float(
            improve_raw.get("timeout_seconds", 1800.0), "improve.timeout_seconds"
        ),
        max_changed_files=_as_int(
            improve_raw.get("max_changed_files", 8), "improve.max_changed_files"
        ),
        max_change_bytes=_as_int(
            improve_raw.get("max_change_bytes", 500_000), "improve.max_change_bytes"
        ),
        max_context_chars=_as_int(
            improve_raw.get("max_context_chars", 30_000), "improve.max_context_chars"
        ),
        max_affected_files=_as_int(
            improve_raw.get("max_affected_files", 20), "improve.max_affected_files"
        ),
        allow_build_file_changes=_as_bool(
            improve_raw.get("allow_build_file_changes", False),
            "improve.allow_build_file_changes",
        ),
        research_limit=_as_int(
            improve_raw.get("research_limit", 5), "improve.research_limit"
        ),
        history_limit=_as_int(
            improve_raw.get("history_limit", 10), "improve.history_limit"
        ),
        experiment_root=_as_path(
            improve_raw.get("experiment_root", ".mcai/improve"),
            "improve.experiment_root",
        ),
    )

    mobile = MobileSettings(
        host=_as_str(mobile_raw.get("host", "127.0.0.1"), "mobile.host"),
        port=_as_int(mobile_raw.get("port", 8765), "mobile.port"),
        allow_lan=_as_bool(mobile_raw.get("allow_lan", False), "mobile.allow_lan"),
        allowed_origins=_as_str_tuple(
            mobile_raw.get("allowed_origins", ()), "mobile.allowed_origins"
        ),
        auth_token_env=_as_str(
            mobile_raw.get("auth_token_env", "MCAI_MOBILE_TOKEN"),
            "mobile.auth_token_env",
        ),
        session_ttl_seconds=_as_int(
            mobile_raw.get("session_ttl_seconds", 3600),
            "mobile.session_ttl_seconds",
        ),
        secure_cookie=_as_bool(
            mobile_raw.get("secure_cookie", False), "mobile.secure_cookie"
        ),
        request_body_limit=_as_int(
            mobile_raw.get("request_body_limit", 65_536),
            "mobile.request_body_limit",
        ),
        rate_limit_per_minute=_as_int(
            mobile_raw.get("rate_limit_per_minute", 120),
            "mobile.rate_limit_per_minute",
        ),
        login_rate_limit_per_minute=_as_int(
            mobile_raw.get("login_rate_limit_per_minute", 10),
            "mobile.login_rate_limit_per_minute",
        ),
        max_queued_tasks=_as_int(
            mobile_raw.get("max_queued_tasks", 20), "mobile.max_queued_tasks"
        ),
        task_history_limit=_as_int(
            mobile_raw.get("task_history_limit", 50), "mobile.task_history_limit"
        ),
        task_timeout_seconds=_as_float(
            mobile_raw.get("task_timeout_seconds", 1800.0),
            "mobile.task_timeout_seconds",
        ),
        project_root=_as_path(
            mobile_raw.get("project_root", "."), "mobile.project_root"
        ),
        state_root=_as_path(
            mobile_raw.get("state_root", ".mcai/mobile"), "mobile.state_root"
        ),
    )

    return Settings(
        environment=_as_str(data.get("environment", "development"), "environment"),
        log_level=_as_str(data.get("log_level", "INFO"), "log_level"),
        log_format=_as_str(data.get("log_format", "json"), "log_format"),
        execution=execution,
        knowledge=knowledge,
        embeddings=embeddings,
        llm=llm,
        vision=vision,
        runtime=runtime,
        improve=improve,
        mobile=mobile,
    )


def _require_non_empty(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{name} must not be empty")
    return value.strip()


def _parse_bool(name: str, value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean")


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _parse_float(name: str, value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be a number, got {value!r}") from exc


def _parse_int(name: str, value: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be an integer, got {value!r}") from exc


def _as_str(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise ConfigError(f"{name} must be a string")
    return value


def _as_str_tuple(value: Any, name: str) -> tuple[str, ...]:
    if isinstance(value, str):
        raise ConfigError(f"{name} must be a list of strings, not a string")
    if not isinstance(value, (list, tuple)):
        raise ConfigError(f"{name} must be a list of strings")
    return tuple(value)


def _as_float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{name} must be a number")
    return float(value)


def _as_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{name} must be a boolean")
    return value


def _as_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} must be an integer")
    return value


def _as_path(value: Any, name: str) -> Path:
    if not isinstance(value, (str, Path)):
        raise ConfigError(f"{name} must be a path")
    return Path(value).expanduser()


def _as_optional_path(value: Any, name: str) -> Path | None:
    if value is None:
        return None
    return _as_path(value, name)
