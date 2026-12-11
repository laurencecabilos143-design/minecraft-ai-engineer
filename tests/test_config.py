"""Tests for configuration loading and validation."""

from __future__ import annotations

import json

import pytest

from mcai.config import (
    ExecutionPolicy,
    Settings,
    find_config_path,
    get_secret,
    is_secret_name,
    load_settings,
    redact_mapping,
)
from mcai.errors import ConfigError


def _write_config(tmp_path, body: str):
    path = tmp_path / "mcai.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(env={})

    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"
    assert settings.execution.allowed_executables == ()
    assert settings.execution.timeout_seconds == 60.0
    assert settings.execution.max_output_bytes == 1_000_000
    assert "PATH" in settings.execution.env_allowlist
    assert "bash" in settings.execution.denied_executables


def test_loads_toml(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
environment = "test"
log_level = "debug"
log_format = "text"

[execution]
allowed_executables = ["java", "gradle"]
timeout_seconds = 12.5
max_output_bytes = 2048
workspace_root = "{tmp_path / 'ws'}"
""",
    )

    settings = load_settings(path, env={})

    assert settings.environment == "test"
    assert settings.log_level == "DEBUG"
    assert settings.log_format == "text"
    assert settings.execution.allowed_executables == ("java", "gradle")
    assert settings.execution.timeout_seconds == 12.5
    assert settings.execution.max_output_bytes == 2048
    assert settings.execution.workspace_root == tmp_path / "ws"


def test_env_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        env={
            "MCAI_ENVIRONMENT": "production",
            "MCAI_LOG_LEVEL": "warning",
            "MCAI_LOG_FORMAT": "text",
            "MCAI_WORKSPACE_ROOT": str(tmp_path / "ws"),
            "MCAI_EXEC_ALLOWED": "java, gradle",
            "MCAI_EXEC_DENIED": "rm, sudo",
            "MCAI_EXEC_TIMEOUT": "3.5",
            "MCAI_EXEC_MAX_OUTPUT": "4096",
            "MCAI_EXEC_ENV_ALLOWLIST": "PATH, HOME",
        }
    )

    assert settings.environment == "production"
    assert settings.log_level == "WARNING"
    assert settings.log_format == "text"
    assert settings.execution.allowed_executables == ("java", "gradle")
    assert settings.execution.denied_executables == ("rm", "sudo")
    assert settings.execution.timeout_seconds == 3.5
    assert settings.execution.max_output_bytes == 4096
    assert settings.execution.env_allowlist == ("PATH", "HOME")
    assert settings.execution.workspace_root == tmp_path / "ws"


def test_env_overrides_file(tmp_path):
    path = _write_config(
        tmp_path,
        'environment = "development"\nlog_level = "INFO"\n',
    )
    settings = load_settings(
        path,
        env={"MCAI_ENVIRONMENT": "production", "MCAI_LOG_LEVEL": "debug"},
    )

    assert settings.environment == "production"
    assert settings.log_level == "DEBUG"


def test_empty_env_allowlist_is_allowed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(env={"MCAI_EXEC_ALLOWED": ""})
    assert settings.execution.allowed_executables == ()


def test_missing_explicit_config_raises(tmp_path):
    with pytest.raises(ConfigError, match="config file not found"):
        load_settings(tmp_path / "missing.toml", env={})


def test_missing_env_config_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="MCAI_CONFIG"):
        load_settings(env={"MCAI_CONFIG": str(tmp_path / "missing.toml")})


def test_unknown_top_level_key_raises(tmp_path):
    path = _write_config(tmp_path, "bogus = 1\n")
    with pytest.raises(ConfigError, match="unknown config keys"):
        load_settings(path, env={})


def test_unknown_execution_key_raises(tmp_path):
    path = _write_config(tmp_path, "[execution]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown execution config keys"):
        load_settings(path, env={})


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_invalid_timeout_raises(tmp_path, value):
    path = _write_config(tmp_path, f"[execution]\ntimeout_seconds = {value}\n")
    with pytest.raises(ConfigError):
        load_settings(path, env={})


def test_invalid_timeout_env_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="MCAI_EXEC_TIMEOUT"):
        load_settings(env={"MCAI_EXEC_TIMEOUT": "soon"})


def test_invalid_log_level_raises(tmp_path):
    path = _write_config(tmp_path, 'log_level = "LOUD"\n')
    with pytest.raises(ConfigError, match="log_level"):
        load_settings(path, env={})


def test_invalid_log_format_raises(tmp_path):
    path = _write_config(tmp_path, 'log_format = "xml"\n')
    with pytest.raises(ConfigError, match="log_format"):
        load_settings(path, env={})


def test_allowed_executables_must_be_list(tmp_path):
    path = _write_config(tmp_path, '[execution]\nallowed_executables = "java"\n')
    with pytest.raises(ConfigError, match="must be a list"):
        load_settings(path, env={})


def test_invalid_toml_raises(tmp_path):
    path = _write_config(tmp_path, "this is not toml =\n")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_settings(path, env={})


def test_find_config_path_default_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert find_config_path(env={}) is None


def test_find_config_path_explicit(tmp_path):
    path = _write_config(tmp_path, "")
    assert find_config_path(path, env={}) == path


def test_to_dict_is_json_serializable():
    data = Settings().to_dict()
    assert json.loads(json.dumps(data))["execution"]["timeout_seconds"] == 60.0


def test_execution_policy_rejects_empty_entry():
    with pytest.raises(ConfigError, match="must not be empty"):
        ExecutionPolicy(allowed_executables=("java", ""))


def test_secret_name_detection():
    assert is_secret_name("GITHUB_TOKEN")
    assert is_secret_name("db_password")
    assert is_secret_name("OPENAI_API_KEY")
    assert not is_secret_name("PATH")


def test_get_secret_reads_env_without_defaulting():
    assert get_secret("TOKEN", env={"TOKEN": "value"}) == "value"
    assert get_secret("TOKEN", env={}) is None
    assert get_secret("TOKEN", env={"TOKEN": ""}) is None


def test_redact_mapping_masks_nested_secrets():
    redacted = redact_mapping(
        {
            "run_id": "r1",
            "api_key": "abc",
            "nested": {"password": "p", "ok": 1},
            "items": [{"token": "t"}],
        }
    )
    assert redacted["run_id"] == "r1"
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["nested"]["password"] == "***REDACTED***"
    assert redacted["nested"]["ok"] == 1
    assert redacted["items"][0]["token"] == "***REDACTED***"


def test_execution_policy_rejects_none_entries():
    with pytest.raises(ConfigError, match="must be a list"):
        ExecutionPolicy(allowed_executables=None)  # type: ignore[arg-type]
