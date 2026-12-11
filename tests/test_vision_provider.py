"""Tests for the replaceable vision provider and OpenAI-compatible transport."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from mcai.config import VisionSettings
from mcai.errors import VisionProviderError, VisionUnavailable
from mcai.vision.factory import create_vision_provider, vision_provider_status
from mcai.vision.images import load_image
from mcai.vision.openai import OpenAICompatibleVisionProvider

from vision_helpers import scene_payload, write_png


def _settings(**kwargs) -> VisionSettings:
    return replace(
        VisionSettings(),
        provider="openai",
        base_url="https://vision.example/v1",
        model="vision-test",
        api_key_env="TEST_VISION_KEY",
        **kwargs,
    )


def test_openai_provider_sends_images_and_parses_content(tmp_path):
    image = load_image(write_png(tmp_path / "scene.png"), VisionSettings())
    calls = []

    def transport(url, headers, body):
        calls.append((url, headers, json.loads(body.decode("utf-8"))))
        return 200, json.dumps(
            {
                "choices": [
                    {"message": {"content": json.dumps(scene_payload())}}
                ]
            }
        ).encode("utf-8")

    provider = OpenAICompatibleVisionProvider(
        base_url="https://vision.example/v1",
        model="vision-test",
        api_key="secret",
        transport=transport,
    )
    text = provider.analyze(
        [image], "Inspect this scene", max_tokens=123, temperature=0.0
    )

    assert json.loads(text)["summary"].startswith("Mixed forest")
    url, headers, body = calls[0]
    assert url == "https://vision.example/v1/chat/completions"
    assert headers["Authorization"] == "Bearer secret"
    assert body["model"] == "vision-test"
    assert body["max_tokens"] == 123
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_provider_errors_are_clear(tmp_path):
    image = load_image(write_png(tmp_path / "scene.png"), VisionSettings())
    provider = OpenAICompatibleVisionProvider(
        base_url="https://vision.example/v1",
        model="vision-test",
        transport=lambda url, headers, body: (500, b"server error"),
    )
    with pytest.raises(VisionProviderError, match="HTTP 500"):
        provider.analyze([image], "prompt", max_tokens=10, temperature=0)

    bad_json = OpenAICompatibleVisionProvider(
        base_url="https://vision.example/v1",
        model="vision-test",
        transport=lambda url, headers, body: (200, b"not-json"),
    )
    with pytest.raises(VisionProviderError, match="invalid JSON"):
        bad_json.analyze([image], "prompt", max_tokens=10, temperature=0)

    empty = OpenAICompatibleVisionProvider(
        base_url="https://vision.example/v1",
        model="vision-test",
        transport=lambda url, headers, body: (
            200,
            b'{"choices":[{"message":{"content":""}}]}',
        ),
    )
    with pytest.raises(VisionProviderError, match="empty content"):
        empty.analyze([image], "prompt", max_tokens=10, temperature=0)


def test_provider_requires_images_and_prompt(tmp_path):
    image = load_image(write_png(tmp_path / "scene.png"), VisionSettings())
    provider = OpenAICompatibleVisionProvider(
        base_url="https://vision.example/v1",
        model="vision-test",
        transport=lambda url, headers, body: (200, b"{}"),
    )
    with pytest.raises(VisionProviderError, match="at least one image"):
        provider.analyze([], "prompt", max_tokens=10, temperature=0)
    with pytest.raises(VisionProviderError, match="prompt"):
        provider.analyze([image], " ", max_tokens=10, temperature=0)


def test_factory_handles_missing_credentials_and_unsupported_provider():
    settings = _settings()
    with pytest.raises(VisionUnavailable, match="TEST_VISION_KEY"):
        create_vision_provider(settings, env={})

    provider = create_vision_provider(settings, env={"TEST_VISION_KEY": "secret"})
    assert provider is not None
    assert provider.name == "openai"

    unsupported = replace(VisionSettings(), provider="none")
    assert create_vision_provider(unsupported, env={}) is None

    with pytest.raises(VisionUnavailable, match="unsupported"):
        create_vision_provider(
            SimpleNamespace(provider="unknown", enabled=True), env={}
        )


def test_provider_status_reports_readiness_without_claiming_connectivity():
    disabled = vision_provider_status(VisionSettings(), env={})
    assert disabled.configured is False
    assert disabled.ready is False
    assert "disabled" in disabled.reason

    missing = vision_provider_status(_settings(), env={})
    assert missing.configured is True
    assert missing.credential_present is False
    assert missing.ready is False
    assert "TEST_VISION_KEY" in missing.reason

    ready = vision_provider_status(_settings(), env={"TEST_VISION_KEY": "secret"})
    assert ready.ready is True
    assert "connectivity" in ready.reason
