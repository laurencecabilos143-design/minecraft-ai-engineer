"""OpenAI-compatible chat-completion provider.

The provider also works with local OpenAI-compatible servers. The API key is held
only in memory and is never logged or stored.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Sequence

from mcai.errors import LLMError

from .base import ChatMessage, LLMProvider, LLMTransport


class OpenAICompatibleLLMProvider(LLMProvider):
    """Chat completions from an OpenAI-compatible ``/chat/completions`` endpoint."""

    name = "openai"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 60.0,
        transport: LLMTransport | None = None,
        max_bytes: int = 5_000_000,
    ) -> None:
        if not base_url:
            raise LLMError("llm.base_url is required")
        if not model:
            raise LLMError("llm.model is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._api_key = api_key or None
        self._transport = transport or self._default_transport

    def __repr__(self) -> str:
        return (
            "OpenAICompatibleLLMProvider("
            f"base_url={self.base_url!r}, model={self.model!r})"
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
                    raise LLMError(f"LLM response exceeds max_bytes for {url}")
                return int(response.status), data
        except urllib.error.HTTPError as exc:
            data = exc.read(self.max_bytes + 1)
            if len(data) > self.max_bytes:
                raise LLMError(f"LLM error response exceeds max_bytes for {url}")
            return int(exc.code), data
        except urllib.error.URLError as exc:
            raise LLMError(
                f"LLM provider network error for {url}: {exc.reason}"
            ) from exc
        except (TimeoutError, OSError) as exc:
            raise LLMError(f"LLM provider network error for {url}: {exc}") from exc

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> str:
        if not messages:
            raise LLMError("LLM request must contain at least one message")
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(
            {
                "model": self.model,
                "messages": [message.to_dict() for message in messages],
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        status, data = self._transport(url, headers, body)
        if status >= 400:
            raise LLMError(f"LLM provider returned HTTP {status}")
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise LLMError("LLM provider returned invalid JSON") from exc

        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices:
            raise LLMError("LLM provider returned no choices")
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM provider returned empty content")
        return content.strip()
