"""Token login and server-side session handling for the mobile API."""

from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
from http.cookies import SimpleCookie
from typing import Mapping

from mcai.config import MobileSettings
from mcai.errors import MobileError

from .models import Session

SESSION_COOKIE = "mcai_mobile_session"
_MAX_SESSIONS = 20


class AuthManager:
    """Compare a configured token without retaining it in responses or logs."""

    def __init__(
        self,
        settings: MobileSettings,
        *,
        env: Mapping[str, str] | None = None,
        clock=time.monotonic,
    ) -> None:
        self.settings = settings
        self.env = os.environ if env is None else env
        self.clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.RLock()
        token = self.env.get(settings.auth_token_env, "")
        if not token:
            raise MobileError(
                f"mobile authentication token is not set in "
                f"{settings.auth_token_env}; export a token of at least 16 characters"
            )
        if len(token) < 16:
            raise MobileError(
                f"mobile authentication token in {settings.auth_token_env} "
                "must be at least 16 characters"
            )
        self._token = token

    def login(self, token: str) -> Session | None:
        if not isinstance(token, str):
            return None
        if not hmac.compare_digest(
            token.encode("utf-8"), self._token.encode("utf-8")
        ):
            return None
        return self._new_session()

    def _new_session(self) -> Session:
        now = self.clock()
        session = Session(
            session_id=secrets.token_urlsafe(32),
            csrf_token=secrets.token_urlsafe(32),
            created_at=now,
            expires_at=now + self.settings.session_ttl_seconds,
        )
        with self._lock:
            self._prune_locked(now)
            if len(self._sessions) >= _MAX_SESSIONS:
                oldest = min(
                    self._sessions.values(), key=lambda item: item.created_at
                )
                self._sessions.pop(oldest.session_id, None)
            self._sessions[session.session_id] = session
        return session

    def authenticate(self, cookie_header: str | None) -> Session | None:
        session_id = self._session_id_from_cookie(cookie_header)
        if not session_id:
            return None
        now = self.clock()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if session.expired(now):
                self._sessions.pop(session_id, None)
                return None
            return session

    def validate_csrf(self, session: Session, token: str | None) -> bool:
        if not isinstance(token, str) or not token:
            return False
        return hmac.compare_digest(
            token.encode("utf-8"), session.csrf_token.encode("utf-8")
        )

    def logout(self, session: Session | None) -> None:
        if session is None:
            return
        with self._lock:
            self._sessions.pop(session.session_id, None)

    def session_cookie(self, session: Session) -> str:
        parts = [
            f"{SESSION_COOKIE}={session.session_id}",
            "Path=/",
            "HttpOnly",
            "SameSite=Strict",
            f"Max-Age={self.settings.session_ttl_seconds}",
        ]
        if self.settings.secure_cookie:
            parts.append("Secure")
        return "; ".join(parts)

    def clear_cookie(self) -> str:
        parts = [
            f"{SESSION_COOKIE}=",
            "Path=/",
            "HttpOnly",
            "SameSite=Strict",
            "Max-Age=0",
        ]
        if self.settings.secure_cookie:
            parts.append("Secure")
        return "; ".join(parts)

    def _session_id_from_cookie(self, header: str | None) -> str | None:
        if not header:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(header)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return morsel.value if morsel is not None else None

    def _prune_locked(self, now: float) -> None:
        expired = [
            session_id
            for session_id, session in self._sessions.items()
            if session.expired(now)
        ]
        for session_id in expired:
            self._sessions.pop(session_id, None)
