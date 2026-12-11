"""Redact secret-looking values before build output is stored or shown."""

from __future__ import annotations

import os
from typing import Mapping

from mcai.config.secrets import REDACTED, is_secret_name
from mcai.project.models import redact_build_text


def redact_build_output(text: str, env: Mapping[str, str] | None = None) -> str:
    """Mask secret assignments and known secret environment values."""
    env = os.environ if env is None else env
    redacted = redact_build_text(text)
    for name, value in env.items():
        if not value or len(value) < 4 or not is_secret_name(name):
            continue
        redacted = redacted.replace(value, REDACTED)
    return redacted
