"""Load settings from defaults, an optional TOML file, and environment overrides."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any, Mapping

from mcai.errors import ConfigError

from .models import ExecutionPolicy, Settings

ENV_CONFIG_PATH = "MCAI_CONFIG"
DEFAULT_CONFIG_RELATIVE_PATH = Path("config") / "mcai.toml"

_TOP_LEVEL_KEYS = frozenset({"environment", "log_level", "log_format", "execution"})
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


def _apply_env(data: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    result = dict(data)
    execution_raw = result.get("execution", {})
    if execution_raw is None:
        execution_raw = {}
    if not isinstance(execution_raw, dict):
        raise ConfigError("execution must be a table/section")
    execution = dict(execution_raw)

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

    result["execution"] = execution
    return result


def _build_settings(data: dict[str, Any]) -> Settings:
    if not isinstance(data, dict):
        raise ConfigError("config root must be a table")

    unknown = set(data) - _TOP_LEVEL_KEYS
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(sorted(unknown))}")

    execution_raw = data.get("execution", {})
    if execution_raw is None:
        execution_raw = {}
    if not isinstance(execution_raw, dict):
        raise ConfigError("execution must be a table/section")

    unknown_execution = set(execution_raw) - _EXECUTION_KEYS
    if unknown_execution:
        raise ConfigError(
            "unknown execution config keys: "
            + ", ".join(sorted(unknown_execution))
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

    return Settings(
        environment=_as_str(data.get("environment", "development"), "environment"),
        log_level=_as_str(data.get("log_level", "INFO"), "log_level"),
        log_format=_as_str(data.get("log_format", "json"), "log_format"),
        execution=execution,
    )


def _require_non_empty(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{name} must not be empty")
    return value.strip()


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


def _as_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} must be an integer")
    return value


def _as_optional_path(value: Any, name: str) -> Path | None:
    if value is None:
        return None
    if not isinstance(value, (str, Path)):
        raise ConfigError(f"{name} must be a path")
    return Path(value).expanduser()
