"""Structured logging with context binding and secret redaction."""

from __future__ import annotations

import contextlib
import json
import logging
import sys
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from typing import Any, Iterator

from mcai.config.models import Settings
from mcai.config.secrets import redact_mapping

_LOG_CONTEXT: ContextVar[dict[str, Any]] = ContextVar("mcai_log_context", default={})
_HANDLER_MARKER = "_mcai_handler"

_STANDARD_RECORD_KEYS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__
) | frozenset({"message", "asctime", "taskName"})


def set_context(**fields: Any) -> Token[dict[str, Any]]:
    """Merge fields into the current logging context."""
    return _LOG_CONTEXT.set({**_LOG_CONTEXT.get(), **fields})


def reset_context(token: Token[dict[str, Any]]) -> None:
    """Restore a previous logging context."""
    _LOG_CONTEXT.reset(token)


def clear_context() -> None:
    """Remove all fields from the current logging context."""
    _LOG_CONTEXT.set({})


@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Temporarily add fields to the logging context."""
    token = set_context(**fields)
    try:
        yield
    finally:
        reset_context(token)


def _timestamp(record: logging.LogRecord) -> str:
    moment = datetime.fromtimestamp(record.created, tz=timezone.utc)
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in _STANDARD_RECORD_KEYS and not key.startswith("_")
    }


class JsonFormatter(logging.Formatter):
    """Render one JSON object per log record."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {}
        payload.update(_LOG_CONTEXT.get())
        payload.update(_extra_fields(record))
        payload.update(
            {
                "timestamp": _timestamp(record),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )
        payload = redact_mapping(payload)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack_info"] = record.stack_info
        return json.dumps(payload, default=str, ensure_ascii=False, sort_keys=True)


class TextFormatter(logging.Formatter):
    """Render a compact, human-readable line with key=value fields."""

    def format(self, record: logging.LogRecord) -> str:
        fields: dict[str, Any] = {}
        fields.update(_LOG_CONTEXT.get())
        fields.update(_extra_fields(record))
        fields = redact_mapping(fields)

        line = (
            f"{_timestamp(record)} {record.levelname:<8} "
            f"{record.name} {record.getMessage()}"
        )
        if fields:
            rendered = " ".join(
                f"{key}={json.dumps(value, default=str, ensure_ascii=False)}"
                for key, value in sorted(fields.items())
            )
            line = f"{line} {rendered}"
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line


def configure_logging(
    settings: Settings,
    *,
    stream: Any | None = None,
) -> logging.Logger:
    """Configure the ``mcai`` logger from settings. Safe to call repeatedly."""
    levels = logging.getLevelNamesMapping()
    level = levels.get(settings.log_level.upper())
    if level is None:
        raise ValueError(f"unknown log level: {settings.log_level}")

    logger = logging.getLogger("mcai")
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_MARKER, False):
            logger.removeHandler(handler)
            handler.close()

    logger.setLevel(level)
    logger.propagate = False

    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    setattr(handler, _HANDLER_MARKER, True)
    handler.setLevel(level)
    handler.setFormatter(
        JsonFormatter() if settings.log_format == "json" else TextFormatter()
    )
    logger.addHandler(handler)
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a logger under the ``mcai`` namespace."""
    if not name or name == "mcai":
        return logging.getLogger("mcai")
    if name.startswith("mcai."):
        return logging.getLogger(name)
    return logging.getLogger(f"mcai.{name}")
