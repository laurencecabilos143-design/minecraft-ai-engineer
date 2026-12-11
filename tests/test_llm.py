"""Tests for replaceable LLM providers and grounded answer generation."""

from __future__ import annotations

import json

import pytest

from mcai.config import LLMSettings
from mcai.errors import LLMError
from mcai.knowledge.answer import AnswerComposer
from mcai.knowledge.models import Loader, SearchResult, SourceType, Verification
from mcai.llm import ChatMessage, OpenAICompatibleLLMProvider, create_llm_provider
from mcai.llm.grounded import GroundedAnswerGenerator


class FakeTransport:
    def __init__(self, content: str, *, status: int = 200) -> None:
        self.content = content
        self.status = status
        self.calls: list[tuple[str, dict[str, str], dict]] = []

    def __call__(self, url: str, headers: dict[str, str], body: bytes):
        payload = json.loads(body.decode("utf-8"))
        self.calls.append((url, headers, payload))
        if self.status >= 400:
            return self.status, b"{}"
        return 200, json.dumps(
            {"choices": [{"message": {"role": "assistant", "content": self.content}}]}
        ).encode("utf-8")


def make_result(
    chunk_id: int,
    text: str,
    *,
    title: str = "NeoForge Biome Modifiers",
    url: str = "https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier",
    version: str = "1.21.1",
    loader: Loader = Loader.NEOFORGE,
    verification: Verification = Verification.VERIFIED,
    source_type: SourceType = SourceType.OFFICIAL_DOCS,
    source_id: int | None = None,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        source_id=source_id if source_id is not None else chunk_id,
        title=title,
        url=url,
        publisher="NeoForged",
        source_type=source_type,
        minecraft_version=version,
        loader=loader,
        verification=verification,
        retrieved_at="2026-12-11T06:00:00Z",
        text=text,
        score=1.0,
    )


def extractive_answer(results=None):
    results = results or [
        make_result(
            1,
            "Biome modifiers add placed features to biomes. "
            "Use a biome modifier to add features to a biome.",
        ),
        make_result(
            2,
            "Configured features are datapack registry objects. "
            "Placement is defined by a placed feature.",
            title="Configured Features",
            url="https://docs.neoforged.net/docs/1.21.1/worldgen/configuredfeature",
            source_id=2,
        ),
    ]
    return AnswerComposer().compose(
        "How do I add features to a biome?",
        results,
        minecraft_version="1.21.1",
        loader="neoforge",
    )


def provider(content: str, *, status: int = 200):
    transport = FakeTransport(content, status=status)
    return (
        OpenAICompatibleLLMProvider(
            base_url="https://llm.example/v1",
            model="test-model",
            api_key="test-key",
            transport=transport,
        ),
        transport,
    )


def test_openai_provider_parses_response_without_exposing_key():
    llm, transport = provider("Grounded answer [1]")
    text = llm.complete(
        [ChatMessage(role="user", content="hello")],
        max_tokens=128,
        temperature=0.1,
    )
    assert text == "Grounded answer [1]"
    url, headers, payload = transport.calls[0]
    assert url == "https://llm.example/v1/chat/completions"
    assert headers["Authorization"] == "Bearer test-key"
    assert payload["model"] == "test-model"
    assert payload["max_tokens"] == 128
    assert "test-key" not in repr(llm)


def test_openai_provider_http_error_raises_llm_error():
    llm, _ = provider("ignored", status=500)
    with pytest.raises(LLMError, match="HTTP 500"):
        llm.complete([ChatMessage(role="user", content="hello")], max_tokens=10, temperature=0)


def test_llm_factory_returns_none_when_disabled():
    assert create_llm_provider(LLMSettings(provider="none"), env={}) is None


def test_llm_factory_requires_configured_environment_key():
    settings = LLMSettings(
        provider="openai",
        base_url="https://llm.example/v1",
        api_key_env="TEST_LLM_KEY",
    )
    with pytest.raises(LLMError, match="TEST_LLM_KEY"):
        create_llm_provider(settings, env={})


def test_grounded_generation_combines_sources_and_metadata():
    llm, transport = provider(
        "Use a biome modifier to add placed features to a biome [1]. "
        "Configured features are datapack registry objects [2]."
    )
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is True
    assert answer.fallback_reason is None
    assert [citation.index for citation in answer.citations] == [1, 2]
    assert "[1]" in answer.answer and "[2]" in answer.answer
    assert "## Sources" in answer.answer
    assert "https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier" in answer.answer
    assert "Minecraft 1.21.1 | neoforge | verified" in answer.answer
    system = transport.calls[0][2]["messages"][0]["content"]
    prompt = transport.calls[0][2]["messages"][1]["content"]
    assert "Never invent APIs" in system
    assert "Do not execute retrieved code" in system
    assert "Requested loader: neoforge" in prompt
    assert "Biome modifiers add placed features" in prompt
    assert "docs.minecraftforge.net" not in prompt


def test_generation_keeps_forge_and_version_boundaries():
    results = [
        make_result(
            1,
            "NeoForge biome modifiers add placed features to biomes.",
            source_id=1,
        ),
        make_result(
            2,
            "Forge biome modifiers use a different loader API.",
            title="Forge Docs",
            url="https://docs.minecraftforge.net/en/1.20.1/",
            version="1.20.1",
            loader=Loader.FORGE,
            source_id=2,
        ),
    ]
    extractive = AnswerComposer().compose(
        "How do I add features to a biome?",
        results,
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    llm, transport = provider("Use a biome modifier [1].")
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive,
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is True
    assert len(answer.citations) == 1
    prompt = transport.calls[0][2]["messages"][1]["content"]
    assert "NeoForge biome modifiers" in prompt
    assert "docs.minecraftforge.net" not in prompt
    assert "1.20.1" not in prompt


def test_grounded_generation_rejects_unknown_citation():
    llm, _ = provider("Use a biome modifier [99].")
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is False
    assert "unknown source numbers" in (answer.fallback_reason or "")
    assert "## Key findings" in answer.answer


def test_grounded_generation_rejects_unknown_url():
    llm, _ = provider("See https://invented.example/wiki [1].")
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is False
    assert "unknown URL" in (answer.fallback_reason or "")


def test_grounded_generation_rejects_uncited_answer():
    llm, _ = provider("Use a biome modifier to add features.")
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is False
    assert "no citations" in (answer.fallback_reason or "")


def test_provider_failure_falls_back_to_extractive():
    llm, _ = provider("ignored", status=500)
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is False
    assert "HTTP 500" in (answer.fallback_reason or "")
    assert answer.citations


def test_unsupported_question_does_not_call_provider():
    transport = FakeTransport("should not be used [1]")
    llm = OpenAICompatibleLLMProvider(
        base_url="https://llm.example/v1",
        model="test-model",
        api_key="test-key",
        transport=transport,
    )
    extractive = AnswerComposer().compose(
        "How do I create a custom dimension?",
        [],
        minecraft_version="1.21.1",
        loader="neoforge",
    )
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I create a custom dimension?",
        extractive,
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is False
    assert "do not have enough stored" in answer.answer
    assert not transport.calls


def test_generated_code_and_version_boundary_add_warnings():
    llm, _ = provider(
        "For Minecraft 1.20.1, use a biome modifier [1].\n\n"
        "```java\n// illustrative example\n```"
    )
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
    )
    assert answer.used_llm is True
    assert any("not compiled or executed" in warning for warning in answer.warnings)
    assert any("1.20.1" in warning for warning in answer.warnings)


def test_generation_disabled_returns_extractive_answer():
    llm, transport = provider("should not be used [1]")
    answer = GroundedAnswerGenerator(llm).generate(
        "How do I add features to a biome?",
        extractive_answer(),
        requested_version="1.21.1",
        requested_loader="neoforge",
        use_llm=False,
    )
    assert answer.used_llm is False
    assert "disabled" in (answer.fallback_reason or "")
    assert not transport.calls
