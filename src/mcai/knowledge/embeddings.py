"""Replaceable embedding providers and vector helpers.

The default provider is an offline feature-hashing vectorizer. It is deterministic
and requires no model download or API key, but it is lexical rather than neural
semantic. A real neural embedding service can be plugged in through the
OpenAI-compatible provider without changing the store or research code.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from array import array
from typing import Callable, Mapping, Sequence

from mcai.config import EmbeddingSettings
from mcai.errors import EmbeddingError

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

EmbeddingTransport = Callable[[str, dict[str, str], bytes], tuple[int, bytes]]


def normalize_vector(vector: Sequence[float]) -> list[float]:
    values = [float(value) for value in vector]
    norm = math.sqrt(sum(value * value for value in values))
    if norm == 0.0:
        return values
    return [value / norm for value in values]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (left_norm * right_norm)))


def serialize_vector(vector: Sequence[float]) -> bytes:
    return array("f", (float(value) for value in vector)).tobytes()


def deserialize_vector(blob: bytes, dimensions: int) -> list[float]:
    values = array("f")
    values.frombytes(blob)
    if len(values) != dimensions:
        raise EmbeddingError(
            f"stored vector has {len(values)} dimensions, expected {dimensions}"
        )
    return list(values)


class EmbeddingProvider(ABC):
    """Minimal provider interface used by the store and research service."""

    name: str
    model: str
    dimensions: int

    @property
    def identifier(self) -> str:
        return f"{self.name}:{self.model}:{self.dimensions}"

    @abstractmethod
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one L2-normalized vector per input text."""


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Offline feature-hashing vectors over word unigrams and bigrams."""

    name = "local-hash"

    def __init__(self, *, dimensions: int = 512, model: str = "local-hash-v1") -> None:
        if dimensions <= 0:
            raise EmbeddingError("embedding dimensions must be positive")
        self.dimensions = dimensions
        self.model = model

    def _features(self, text: str):
        words = _TOKEN_RE.findall(text.lower())
        for word in words:
            yield word, 1.0
        for left, right in zip(words, words[1:]):
            yield f"{left}__{right}", 0.5

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for feature, weight in self._features(text):
                digest = hashlib.blake2b(
                    feature.encode("utf-8"), digest_size=8
                ).digest()
                value = int.from_bytes(digest, "big")
                index = value % self.dimensions
                sign = 1.0 if value & 1 else -1.0
                vector[index] += sign * weight
            vectors.append(normalize_vector(vector))
        return vectors


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    """Embeddings from an OpenAI-compatible ``/embeddings`` endpoint.

    This also works with local servers such as Ollama's OpenAI-compatible API.
    The API key is held only in memory and is never logged or stored.
    """

    name = "openai"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        dimensions: int,
        api_key: str | None = None,
        timeout_seconds: float = 30.0,
        transport: EmbeddingTransport | None = None,
        max_bytes: int = 5_000_000,
    ) -> None:
        if not base_url:
            raise EmbeddingError("embeddings.base_url is required")
        if not model:
            raise EmbeddingError("embeddings.model is required")
        if dimensions <= 0:
            raise EmbeddingError("embedding dimensions must be positive")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._api_key = api_key or None
        self._transport = transport or self._default_transport

    def __repr__(self) -> str:
        return (
            "OpenAICompatibleEmbeddingProvider("
            f"base_url={self.base_url!r}, model={self.model!r}, "
            f"dimensions={self.dimensions})"
        )

    def _default_transport(
        self, url: str, headers: dict[str, str], body: bytes
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                data = response.read(self.max_bytes + 1)
                if len(data) > self.max_bytes:
                    raise EmbeddingError(
                        f"embedding response exceeds max_bytes for {url}"
                    )
                return int(response.status), data
        except urllib.error.HTTPError as exc:
            return int(exc.code), exc.read(self.max_bytes + 1)
        except urllib.error.URLError as exc:
            raise EmbeddingError(
                f"embedding provider network error for {url}: {exc.reason}"
            ) from exc
        except (TimeoutError, OSError) as exc:
            raise EmbeddingError(
                f"embedding provider network error for {url}: {exc}"
            ) from exc

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self.base_url}/embeddings"
        body = json.dumps(
            {"model": self.model, "input": list(texts)}
        ).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        status, data = self._transport(url, headers, body)
        if status >= 400:
            raise EmbeddingError(f"embedding provider returned HTTP {status}")
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise EmbeddingError("embedding provider returned invalid JSON") from exc

        items = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(items, list) or len(items) != len(texts):
            raise EmbeddingError(
                "embedding provider returned an unexpected number of vectors"
            )
        if not all(isinstance(item, dict) for item in items):
            raise EmbeddingError("embedding provider returned malformed items")
        try:
            ordered = sorted(items, key=lambda item: int(item.get("index", 0)))
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("embedding provider returned malformed items") from exc

        vectors: list[list[float]] = []
        for item in ordered:
            vector = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vector, list) or len(vector) != self.dimensions:
                raise EmbeddingError(
                    "embedding provider returned a vector with the wrong dimensions"
                )
            try:
                vectors.append(normalize_vector([float(value) for value in vector]))
            except (TypeError, ValueError) as exc:
                raise EmbeddingError(
                    "embedding provider returned non-numeric vector values"
                ) from exc
        return vectors


def create_embedding_provider(
    settings: EmbeddingSettings,
    *,
    env: Mapping[str, str] | None = None,
    transport: EmbeddingTransport | None = None,
) -> EmbeddingProvider | None:
    """Build the configured provider, or return None when embeddings are disabled."""
    if not settings.enabled:
        return None
    if settings.provider == "local-hash":
        return LocalHashEmbeddingProvider(
            dimensions=settings.dimensions, model=settings.model
        )
    if settings.provider == "openai":
        environment = os.environ if env is None else env
        api_key = (
            environment.get(settings.api_key_env) if settings.api_key_env else None
        )
        return OpenAICompatibleEmbeddingProvider(
            base_url=settings.base_url,
            model=settings.model,
            dimensions=settings.dimensions,
            api_key=api_key,
            timeout_seconds=settings.timeout_seconds,
            transport=transport,
        )
    raise EmbeddingError(f"unknown embedding provider: {settings.provider}")
