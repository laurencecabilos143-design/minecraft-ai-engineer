"""Build the configured LLM provider without storing credentials."""

from __future__ import annotations

import os
from typing import Mapping

from mcai.config import LLMSettings
from mcai.errors import LLMError

from .base import LLMProvider, LLMTransport
from .openai import OpenAICompatibleLLMProvider


def create_llm_provider(
    settings: LLMSettings,
    *,
    env: Mapping[str, str] | None = None,
    transport: LLMTransport | None = None,
) -> LLMProvider | None:
    """Return a provider, or None when LLM generation is disabled."""
    if not settings.enabled:
        return None
    if settings.provider == "openai":
        environment = os.environ if env is None else env
        api_key = environment.get(settings.api_key_env) if settings.api_key_env else None
        if not api_key:
            raise LLMError(
                f"llm.api_key_env {settings.api_key_env} is not set; "
                "set the environment variable or use the extractive fallback"
            )
        return OpenAICompatibleLLMProvider(
            base_url=settings.base_url,
            model=settings.model,
            api_key=api_key,
            timeout_seconds=settings.timeout_seconds,
            transport=transport,
        )
    raise LLMError(f"unknown LLM provider: {settings.provider}")
