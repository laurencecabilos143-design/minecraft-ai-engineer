"""Helpers for handling secrets without ever logging their values."""

from __future__ import annotations

import os
from typing import Any, Mapping

REDACTED = "***REDACTED***"

SECRET_NAME_HINTS: tuple[str, ...] = (
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
    "access_key",
)


def is_secret_name(name: str) -> bool:
    """Return True when a key name looks like it holds a secret."""
    lowered = name.lower()
    return any(hint in lowered for hint in SECRET_NAME_HINTS)


def get_secret(name: str, env: Mapping[str, str] | None = None) -> str | None:
    """Read a secret from the environment without logging its value."""
    source = os.environ if env is None else env
    value = source.get(name)
    return value or None


def _redact_value(key: str, value: Any) -> Any:
    if is_secret_name(key):
        return REDACTED
    if isinstance(value, Mapping):
        return redact_mapping(value)
    if isinstance(value, (list, tuple)):
        return [_redact_value(key, item) for item in value]
    return value


def redact_mapping(mapping: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of a mapping with secret-looking values masked."""
    return {key: _redact_value(str(key), value) for key, value in mapping.items()}
