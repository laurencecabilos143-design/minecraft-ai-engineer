"""Origin, host, rate-limit, and response-header controls for the mobile API."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque
from urllib.parse import urlsplit

from mcai.config import MobileSettings


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after: int = 0


class RateLimiter:
    """A small in-memory sliding-window limiter keyed by client address."""

    def __init__(self, limit: int, *, window_seconds: float = 60.0, clock=time.monotonic):
        self.limit = max(1, int(limit))
        self.window_seconds = max(1.0, float(window_seconds))
        self.clock = clock
        self._events: dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> RateDecision:
        now = self.clock()
        cutoff = now - self.window_seconds
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.limit:
                retry = max(1, math.ceil(self.window_seconds - (now - events[0])))
                return RateDecision(False, retry)
            events.append(now)
            return RateDecision(True)


def _format_host(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


class RequestSecurity:
    """Validate browser origins and hosts, and apply request rate limits."""

    def __init__(
        self,
        settings: MobileSettings,
        *,
        port: int,
        host: str | None = None,
        clock=time.monotonic,
    ) -> None:
        self.settings = settings
        self.port = int(port)
        self.clock = clock
        bind_host = settings.host if host is None else host
        origins = set(settings.allowed_origins)
        for local_host in ("127.0.0.1", "localhost", "::1"):
            origins.add(f"http://{_format_host(local_host)}:{self.port}")
        if bind_host not in {"0.0.0.0", "::"}:
            origins.add(f"http://{_format_host(bind_host)}:{self.port}")
        self.allowed_origins = tuple(sorted(origins))
        self.allowed_hosts = frozenset(
            urlsplit(origin).netloc.lower() for origin in self.allowed_origins
        )
        self.global_limiter = RateLimiter(
            settings.rate_limit_per_minute, clock=clock
        )
        self.login_limiter = RateLimiter(
            settings.login_rate_limit_per_minute, clock=clock
        )

    def host_allowed(self, host_header: str | None) -> bool:
        if not host_header:
            return False
        return host_header.strip().lower() in self.allowed_hosts

    def origin_allowed(self, origin: str | None) -> bool:
        if not origin or origin == "null":
            return False
        return origin.strip().lower() in self.allowed_origins

    def allow_request(self, client_ip: str, *, login: bool = False) -> RateDecision:
        decision = self.global_limiter.check(f"global:{client_ip}")
        if not decision.allowed:
            return decision
        if login:
            return self.login_limiter.check(f"login:{client_ip}")
        return decision

    def security_headers(self) -> dict[str, str]:
        return {
            "Content-Security-Policy": (
                "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                "script-src 'self'; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
            ),
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Cache-Control": "no-store",
        }
