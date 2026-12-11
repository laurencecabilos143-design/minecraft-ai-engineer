"""Configuration tests for the bounded improvement engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcai.config import ImprovementSettings, Settings, load_settings
from mcai.errors import ConfigError


def _write_config(tmp_path, body: str):
    path = tmp_path / "mcai.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_improve_defaults():
    settings = Settings()
    assert settings.improve.max_iterations == 3
    assert settings.improve.timeout_seconds == 1800.0
    assert settings.improve.allow_build_file_changes is False
    assert settings.improve.experiment_root.name == "improve"
    assert settings.to_dict()["improve"]["max_iterations"] == 3


def test_improve_toml(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
[improve]
max_iterations = 5
timeout_seconds = 90
max_changed_files = 4
max_change_bytes = 1000
max_context_chars = 2000
max_affected_files = 6
allow_build_file_changes = true
research_limit = 2
history_limit = 3
experiment_root = "{tmp_path / 'memory'}"
""",
    )
    settings = load_settings(path, env={})
    assert settings.improve.max_iterations == 5
    assert settings.improve.timeout_seconds == 90.0
    assert settings.improve.max_changed_files == 4
    assert settings.improve.max_change_bytes == 1000
    assert settings.improve.max_context_chars == 2000
    assert settings.improve.max_affected_files == 6
    assert settings.improve.allow_build_file_changes is True
    assert settings.improve.research_limit == 2
    assert settings.improve.history_limit == 3
    assert settings.improve.experiment_root == tmp_path / "memory"


def test_improve_env_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        env={
            "MCAI_IMPROVE_MAX_ITERATIONS": "4",
            "MCAI_IMPROVE_TIMEOUT": "45",
            "MCAI_IMPROVE_MAX_CHANGED_FILES": "2",
            "MCAI_IMPROVE_MAX_CHANGE_BYTES": "500",
            "MCAI_IMPROVE_MAX_CONTEXT_CHARS": "600",
            "MCAI_IMPROVE_MAX_AFFECTED_FILES": "3",
            "MCAI_IMPROVE_ALLOW_BUILD_FILES": "true",
            "MCAI_IMPROVE_RESEARCH_LIMIT": "1",
            "MCAI_IMPROVE_HISTORY_LIMIT": "2",
            "MCAI_IMPROVE_EXPERIMENT_ROOT": ".mcai/memory",
        }
    )
    assert settings.improve.max_iterations == 4
    assert settings.improve.timeout_seconds == 45.0
    assert settings.improve.max_changed_files == 2
    assert settings.improve.max_change_bytes == 500
    assert settings.improve.max_context_chars == 600
    assert settings.improve.max_affected_files == 3
    assert settings.improve.allow_build_file_changes is True
    assert settings.improve.research_limit == 1
    assert settings.improve.history_limit == 2
    assert settings.improve.experiment_root == Path(".mcai/memory")


def test_improve_unknown_key_raises(tmp_path):
    path = _write_config(tmp_path, "[improve]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown improve config keys"):
        load_settings(path, env={})


@pytest.mark.parametrize("value", [0, -1, 21])
def test_improve_max_iterations_is_bounded(value):
    with pytest.raises(ConfigError):
        ImprovementSettings(max_iterations=value)


def test_improve_requires_positive_timeout():
    with pytest.raises(ConfigError, match="timeout_seconds"):
        ImprovementSettings(timeout_seconds=0)


def test_improve_requires_boolean_build_file_flag():
    with pytest.raises(ConfigError, match="allow_build_file_changes"):
        ImprovementSettings(allow_build_file_changes="yes")  # type: ignore[arg-type]
