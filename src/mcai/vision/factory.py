"""Build vision providers and report their configuration status."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from mcai.config import VisionSettings
from mcai.errors import VisionUnavailable

from .openai import OpenAICompatibleVisionProvider
from .provider import VisionProvider, VisionTransport


@dataclass(frozen=True)
class VisionProviderStatus:
    provider: str
    model: str
    configured: bool
    credential_env: str
    credential_present: bool
    ready: bool
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "model": self.model,
            "configured": self.configured,
            "credential_env": self.credential_env,
            "credential_present": self.credential_present,
            "ready": self.ready,
            "reason": self.reason,
        }


def vision_provider_status(
    settings: VisionSettings,
    *,
    env: Mapping[str, str] | None = None,
) -> VisionProviderStatus:
    environment = os.environ if env is None else env
    if not settings.enabled:
        return VisionProviderStatus(
            provider=settings.provider,
            model=settings.model,
            configured=False,
            credential_env=settings.api_key_env,
            credential_present=False,
            ready=False,
            reason="vision provider is disabled; configure [vision] to analyze images",
        )
    if settings.provider == "openai":
        present = bool(environment.get(settings.api_key_env))
        return VisionProviderStatus(
            provider=settings.provider,
            model=settings.model,
            configured=True,
            credential_env=settings.api_key_env,
            credential_present=present,
            ready=present,
            reason=(
                "provider and credential are configured; connectivity is checked "
                "only when analysis runs"
                if present
                else f"{settings.api_key_env} is not set"
            ),
        )
    return VisionProviderStatus(
        provider=settings.provider,
        model=settings.model,
        configured=False,
        credential_env=settings.api_key_env,
        credential_present=False,
        ready=False,
        reason=f"unsupported vision provider: {settings.provider}",
    )


def create_vision_provider(
    settings: VisionSettings,
    *,
    env: Mapping[str, str] | None = None,
    transport: VisionTransport | None = None,
) -> VisionProvider | None:
    """Return a provider, or ``None`` when visual analysis is disabled."""
    if not settings.enabled:
        return None
    if settings.provider == "openai":
        environment = os.environ if env is None else env
        api_key = environment.get(settings.api_key_env) if settings.api_key_env else None
        if not api_key:
            raise VisionUnavailable(
                f"vision.api_key_env {settings.api_key_env} is not set"
            )
        return OpenAICompatibleVisionProvider(
            base_url=settings.base_url,
            model=settings.model,
            api_key=api_key,
            timeout_seconds=settings.timeout_seconds,
            transport=transport,
        )
    raise VisionUnavailable(f"unsupported vision provider: {settings.provider}")
