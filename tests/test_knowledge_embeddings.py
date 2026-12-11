"""Tests for embedding providers and vector helpers."""

from __future__ import annotations

import json
import math

import pytest

from mcai.config import EmbeddingSettings
from mcai.errors import EmbeddingError
from mcai.knowledge.embeddings import (
    LocalHashEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    cosine_similarity,
    create_embedding_provider,
    deserialize_vector,
    normalize_vector,
    serialize_vector,
)


def test_local_hash_is_deterministic_and_normalized():
    provider = LocalHashEmbeddingProvider(dimensions=128)
    first = provider.embed(["custom biome terrain generation"])[0]
    second = provider.embed(["custom biome terrain generation"])[0]
    assert first == second
    assert len(first) == 128
    assert math.isclose(sum(value * value for value in first), 1.0, rel_tol=1e-6)
    assert any(value != 0.0 for value in first)


def test_local_hash_related_text_is_closer_than_unrelated_text():
    provider = LocalHashEmbeddingProvider(dimensions=256)
    query = provider.embed(["custom biome terrain"])[0]
    related = provider.embed(["biome terrain generation"])[0]
    unrelated = provider.embed(["java list interface"])[0]
    assert cosine_similarity(query, related) > cosine_similarity(query, unrelated)


def test_local_hash_empty_text_is_zero_vector():
    provider = LocalHashEmbeddingProvider(dimensions=32)
    vector = provider.embed([""])[0]
    assert len(vector) == 32
    assert all(value == 0.0 for value in vector)
    assert cosine_similarity(vector, vector) == 0.0


def test_vector_roundtrip_and_dimension_validation():
    vector = [0.25, -0.5, 0.75]
    restored = deserialize_vector(serialize_vector(vector), 3)
    assert restored == pytest.approx(vector)
    with pytest.raises(EmbeddingError, match="dimensions"):
        deserialize_vector(serialize_vector(vector), 4)


def test_normalize_vector_zero_and_nonzero():
    assert normalize_vector([0.0, 0.0]) == [0.0, 0.0]
    normalized = normalize_vector([3.0, 4.0])
    assert normalized == pytest.approx([0.6, 0.8])


def _fake_transport(vectors, status=200, seen=None):
    def transport(url, headers, body):
        if seen is not None:
            seen.append((url, headers, body))
        if status >= 400:
            return status, b'{"error":"no"}'
        payload = {
            "data": [
                {"index": index, "embedding": vector}
                for index, vector in enumerate(vectors)
            ]
        }
        return status, json.dumps(payload).encode()

    return transport


def test_openai_provider_uses_key_without_exposing_it():
    seen = []
    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://embed.example.com/v1",
        model="test-model",
        dimensions=3,
        api_key="super-secret-key",
        transport=_fake_transport([[1, 0, 0], [0, 1, 0]], seen=seen),
    )
    vectors = provider.embed(["first", "second"])
    assert len(vectors) == 2
    assert vectors[0] == pytest.approx([1.0, 0.0, 0.0])
    url, headers, body = seen[0]
    assert url == "https://embed.example.com/v1/embeddings"
    assert headers["Authorization"] == "Bearer super-secret-key"
    assert json.loads(body)["model"] == "test-model"
    assert "super-secret-key" not in repr(provider)


def test_openai_provider_errors_do_not_include_key():
    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://embed.example.com/v1",
        model="test-model",
        dimensions=3,
        api_key="super-secret-key",
        transport=_fake_transport([], status=401),
    )
    with pytest.raises(EmbeddingError, match="HTTP 401") as excinfo:
        provider.embed(["first"])
    assert "super-secret-key" not in str(excinfo.value)


def test_openai_provider_rejects_wrong_dimensions():
    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://embed.example.com/v1",
        model="test-model",
        dimensions=3,
        transport=_fake_transport([[1, 0]]),
    )
    with pytest.raises(EmbeddingError, match="dimensions"):
        provider.embed(["first"])


def test_openai_provider_rejects_wrong_count():
    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://embed.example.com/v1",
        model="test-model",
        dimensions=3,
        transport=_fake_transport([[1, 0, 0]]),
    )
    with pytest.raises(EmbeddingError, match="number of vectors"):
        provider.embed(["first", "second"])


def test_create_provider_none_and_local():
    assert create_embedding_provider(EmbeddingSettings(provider="none")) is None
    provider = create_embedding_provider(
        EmbeddingSettings(provider="local-hash", dimensions=64)
    )
    assert isinstance(provider, LocalHashEmbeddingProvider)
    assert provider.dimensions == 64


def test_create_provider_openai_reads_key_from_environment():
    provider = create_embedding_provider(
        EmbeddingSettings(
            provider="openai",
            model="test-model",
            dimensions=8,
            base_url="https://embed.example.com/v1",
            api_key_env="TEST_EMBEDDINGS_KEY",
        ),
        env={"TEST_EMBEDDINGS_KEY": "env-secret"},
        transport=_fake_transport([[1, 0, 0, 0, 0, 0, 0, 0]]),
    )
    assert isinstance(provider, OpenAICompatibleEmbeddingProvider)
    assert provider.embed(["x"])


def test_openai_provider_rejects_malformed_items():
    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://embed.example.com/v1",
        model="test-model",
        dimensions=8,
        transport=lambda url, headers, body: (200, b'{"data":["bad"]}'),
    )
    with pytest.raises(EmbeddingError, match="malformed"):
        provider.embed(["x"])
