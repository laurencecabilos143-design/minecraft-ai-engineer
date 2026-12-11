"""OpenAI-compatible image-capable chat provider.

The API key is held only in memory. It is never written to reports, logs, or
the command line.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Sequence

from mcai.errors import VisionProviderError

from .images import LoadedImage
from .provider import VisionProvider, VisionTransport


class OpenAICompatibleVisionProvider(VisionProvider):
    """Send text and images to an OpenAI-compatible chat-completions endpoint."""

    name = "openai"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 90.0,
        transport: VisionTransport | None = None,
        max_bytes: int = 8_000_000,
    ) -> None:
        if not base_url:
            raise VisionProviderError("vision.base_url is required")
        if not model:
            raise VisionProviderError("vision.model is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._api_key = api_key or None
        self._transport = transport or self._default_transport

    def __repr__(self) -> str:
        return (
            "OpenAICompatibleVisionProvider("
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
                    raise VisionProviderError(f"vision response exceeds max_bytes for {url}")
                return int(response.status), data
        except urllib.error.HTTPError as exc:
            data = exc.read(self.max_bytes + 1)
            if len(data) > self.max_bytes:
                raise VisionProviderError(f"vision error response exceeds max_bytes for {url}")
            return int(exc.code), data
        except urllib.error.URLError as exc:
            raise VisionProviderError(
                f"vision provider network error for {url}: {exc.reason}"
            ) from exc
        except (TimeoutError, OSError) as exc:
            raise VisionProviderError(
                f"vision provider network error for {url}: {exc}"
            ) from exc

    @staticmethod
    def _image_url(image: LoadedImage) -> str:
        encoded = base64.b64encode(image.data).decode("ascii")
        return f"data:{image.info.mime_type};base64,{encoded}"

    def analyze(
        self,
        images: Sequence[LoadedImage],
        prompt: str,
        *,
        max_tokens: int,
        temperature: float,
    ) -> str:
        if not images:
            raise VisionProviderError("vision request must contain at least one image")
        if not prompt.strip():
            raise VisionProviderError("vision request prompt must not be empty")
        content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
        for image in images:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": self._image_url(image)},
                }
            )
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": content}],
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        status, data = self._transport(url, headers, body)
        if status >= 400:
            raise VisionProviderError(f"vision provider returned HTTP {status}")
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise VisionProviderError("vision provider returned invalid JSON") from exc
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices:
            raise VisionProviderError("vision provider returned no choices")
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content_value = message.get("content") if isinstance(message, dict) else None
        if isinstance(content_value, list):
            content_value = "".join(
                part.get("text", "")
                for part in content_value
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        if not isinstance(content_value, str) or not content_value.strip():
            raise VisionProviderError("vision provider returned empty content")
        return content_value.strip()
