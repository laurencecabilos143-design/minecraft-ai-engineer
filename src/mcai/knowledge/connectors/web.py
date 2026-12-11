"""Fetch documentation pages with allowlisting, caching, and rate limits."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlparse

from mcai.errors import ConnectorError
from mcai.knowledge.cleaning import clean_html, clean_text
from mcai.knowledge.models import KnowledgeDocument, SourceSpec, utc_now

from .base import Connector


@dataclass(frozen=True)
class HttpResponse:
    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    truncated: bool = False


class UrllibHttpClient:
    """Small bounded HTTP client built on the standard library."""

    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent

    def get(
        self,
        url: str,
        *,
        timeout: float,
        max_bytes: int,
    ) -> HttpResponse:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = response.read(max_bytes + 1)
                truncated = len(data) > max_bytes
                if truncated:
                    data = data[:max_bytes]
                headers = {
                    str(key).lower(): str(value)
                    for key, value in response.headers.items()
                }
                return HttpResponse(
                    url=response.geturl(),
                    status=int(response.status),
                    headers=headers,
                    body=data,
                    truncated=truncated,
                )
        except urllib.error.HTTPError as exc:
            raise ConnectorError(f"HTTP {exc.code} fetching {url}") from exc
        except urllib.error.URLError as exc:
            raise ConnectorError(f"network error fetching {url}: {exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise ConnectorError(f"network error fetching {url}: {exc}") from exc


class FileCache:
    """A small on-disk HTTP cache keyed by URL."""

    def __init__(self, directory: str | Path, ttl_seconds: int = 86400) -> None:
        self.directory = Path(directory).expanduser()
        self.ttl_seconds = ttl_seconds

    def _paths(self, url: str) -> tuple[Path, Path]:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.directory / f"{key}.body", self.directory / f"{key}.json"

    def get(self, url: str) -> HttpResponse | None:
        if self.ttl_seconds <= 0:
            return None
        body_path, meta_path = self._paths(url)
        if not body_path.is_file() or not meta_path.is_file():
            return None
        if time.time() - body_path.stat().st_mtime > self.ttl_seconds:
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            body = body_path.read_bytes()
        except (OSError, ValueError):
            return None
        return HttpResponse(
            url=str(meta.get("url", url)),
            status=int(meta.get("status", 200)),
            headers=dict(meta.get("headers", {})),
            body=body,
            truncated=bool(meta.get("truncated", False)),
        )

    def put(self, response: HttpResponse) -> None:
        if self.ttl_seconds <= 0:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        body_path, meta_path = self._paths(response.url)
        body_path.write_bytes(response.body)
        meta_path.write_text(
            json.dumps(
                {
                    "url": response.url,
                    "status": response.status,
                    "headers": response.headers,
                    "truncated": response.truncated,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )


class RateLimiter:
    """Enforce a minimum delay between requests to the same host."""

    def __init__(self, delay_seconds: float = 0.0) -> None:
        self.delay_seconds = max(0.0, float(delay_seconds))
        self._last: dict[str, float] = {}

    def wait(self, host: str) -> None:
        if self.delay_seconds <= 0:
            return
        now = time.monotonic()
        last = self._last.get(host)
        if last is not None:
            remaining = self.delay_seconds - (now - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last[host] = time.monotonic()


class WebConnector(Connector):
    """Fetch a documentation page and turn it into a cited document."""

    def __init__(
        self,
        *,
        allowed_domains: tuple[str, ...],
        user_agent: str,
        timeout_seconds: float = 30.0,
        max_bytes: int = 5_000_000,
        delay_seconds: float = 0.0,
        cache: FileCache | None = None,
        client: UrllibHttpClient | None = None,
        clock=utc_now,
    ) -> None:
        self.allowed_domains = tuple(
            domain.strip().lower() for domain in allowed_domains if domain.strip()
        )
        if not self.allowed_domains:
            raise ConnectorError("allowed_domains must not be empty")
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._client = client or UrllibHttpClient(user_agent)
        self._cache = cache
        self._rate_limiter = RateLimiter(delay_seconds)
        self._clock = clock

    def fetch(self, spec: SourceSpec) -> list[KnowledgeDocument]:
        parsed = urlparse(spec.url)
        if parsed.scheme not in {"http", "https"}:
            raise ConnectorError("web sources must use http or https")
        host = (parsed.hostname or "").lower()
        if not host:
            raise ConnectorError(f"URL has no host: {spec.url}")
        if not _host_allowed(host, self.allowed_domains):
            raise ConnectorError(
                f"host {host!r} is not in knowledge.allowed_domains"
            )

        self._rate_limiter.wait(host)
        refresh = bool(spec.metadata.get("refresh"))
        cached = None if refresh else (self._cache.get(spec.url) if self._cache else None)
        if cached is not None:
            response = cached
            cache_hit = True
        else:
            response = self._client.get(
                spec.url,
                timeout=self.timeout_seconds,
                max_bytes=self.max_bytes,
            )
            if self._cache is not None:
                self._cache.put(response)
            cache_hit = False

        if response.status >= 400:
            raise ConnectorError(f"HTTP {response.status} fetching {spec.url}")

        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type and content_type not in {
            "text/html",
            "application/xhtml+xml",
            "text/plain",
            "text/markdown",
        }:
            raise ConnectorError(
                f"unsupported content type {content_type!r} for {spec.url}"
            )

        charset = _charset(response.headers.get("content-type", ""))
        try:
            text = response.body.decode(charset, errors="replace")
        except LookupError:
            text = response.body.decode("utf-8", errors="replace")

        looks_html = content_type in {"text/html", "application/xhtml+xml"} or (
            "<html" in text[:1000].lower() or "<!doctype html" in text[:1000].lower()
        )
        if looks_html:
            cleaned = clean_html(text)
            content = cleaned.text
            title = spec.title or cleaned.title or spec.url
        else:
            content = clean_text(text)
            title = spec.title or spec.url

        if not content:
            raise ConnectorError(f"no readable text found at {spec.url}")

        metadata = {
            **spec.metadata,
            "status": response.status,
            "content_type": content_type,
            "final_url": response.url,
            "truncated": response.truncated,
            "cache_hit": cache_hit,
            "domain": host,
            "bytes": len(response.body),
        }
        doc_spec = replace(spec, publisher=spec.publisher or host)
        return [
            KnowledgeDocument.from_spec(
                doc_spec,
                content,
                title=title,
                metadata=metadata,
                retrieved_at=self._clock(),
            )
        ]


def _host_allowed(host: str, allowed_domains: tuple[str, ...]) -> bool:
    host = host.lower()
    return any(
        host == domain or host.endswith("." + domain)
        for domain in allowed_domains
    )


def _charset(content_type: str) -> str:
    for part in content_type.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            return value.strip().strip('"').strip("'")
    return "utf-8"
