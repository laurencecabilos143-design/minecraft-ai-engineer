"""Tests for structured logging."""

from __future__ import annotations

import json

from mcai.config import Settings
from mcai.logging import (
    clear_context,
    configure_logging,
    get_logger,
    log_context,
    set_context,
)


def _settings(**overrides) -> Settings:
    values = {"log_level": "DEBUG", "log_format": "json"}
    values.update(overrides)
    return Settings(**values)


def _last_json(err: str) -> dict:
    lines = [line for line in err.splitlines() if line.strip()]
    assert lines, "no log output captured"
    return json.loads(lines[-1])


def test_json_format_includes_core_and_extra_fields(capsys):
    configure_logging(_settings())
    get_logger("test").info("hello", extra={"run_id": "r1"})

    payload = _last_json(capsys.readouterr().err)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "mcai.test"
    assert payload["run_id"] == "r1"
    assert payload["timestamp"].endswith("Z")


def test_log_context_adds_fields(capsys):
    configure_logging(_settings())
    with log_context(run_id="r2", task="terrain"):
        get_logger("test").info("inside")
    get_logger("test").info("outside")

    lines = [line for line in capsys.readouterr().err.splitlines() if line.strip()]
    inside = json.loads(lines[0])
    outside = json.loads(lines[1])
    assert inside["run_id"] == "r2"
    assert inside["task"] == "terrain"
    assert "run_id" not in outside


def test_set_and_clear_context(capsys):
    configure_logging(_settings())
    set_context(run_id="r3")
    clear_context()
    get_logger("test").info("clean")
    payload = _last_json(capsys.readouterr().err)
    assert "run_id" not in payload


def test_secret_fields_are_redacted(capsys):
    configure_logging(_settings())
    get_logger("test").info(
        "secrets",
        extra={"api_key": "abc", "nested": {"password": "p", "ok": 1}},
    )
    payload = _last_json(capsys.readouterr().err)
    assert payload["api_key"] == "***REDACTED***"
    assert payload["nested"]["password"] == "***REDACTED***"
    assert payload["nested"]["ok"] == 1


def test_text_format(capsys):
    configure_logging(_settings(log_format="text"))
    get_logger("test").info("hello", extra={"run_id": "r1"})
    err = capsys.readouterr().err
    assert "hello" in err
    assert 'run_id="r1"' in err


def test_configure_logging_is_idempotent(capsys):
    configure_logging(_settings())
    configure_logging(_settings())
    get_logger("test").info("once")
    lines = [line for line in capsys.readouterr().err.splitlines() if line.strip()]
    assert len(lines) == 1


def test_get_logger_namespace():
    assert get_logger().name == "mcai"
    assert get_logger("mcai").name == "mcai"
    assert get_logger("execution").name == "mcai.execution"
    assert get_logger("mcai.execution").name == "mcai.execution"


def test_debug_is_filtered_at_info_level(capsys):
    configure_logging(_settings(log_level="INFO"))
    get_logger("test").debug("hidden")
    get_logger("test").info("visible")
    lines = [line for line in capsys.readouterr().err.splitlines() if line.strip()]
    assert len(lines) == 1
    assert json.loads(lines[0])["message"] == "visible"
