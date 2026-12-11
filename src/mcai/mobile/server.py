"""Standard-library HTTP server for the authenticated mobile control API."""

from __future__ import annotations

import ipaddress
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Mapping
from urllib.parse import parse_qs, unquote, urlsplit

from mcai.build.redaction import redact_build_output
from mcai.config import Settings
from mcai.errors import McaiError, MobileError

from .auth import AuthManager
from .errors import (
    ApiError,
    ForbiddenError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from .routes import RequestContext, Response, Router, build_router
from .security import RequestSecurity
from .service import MobileService

logger = logging.getLogger("mcai.mobile")

_STATIC_FILES: Mapping[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/app.css": ("app.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class _MobileHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    mobile: "MobileServer"


class MobileServer:
    """Bind a loopback-first HTTP server and own its lifecycle."""

    def __init__(
        self,
        settings: Settings,
        service: MobileService,
        *,
        host: str | None = None,
        port: int | None = None,
        auth: AuthManager | None = None,
    ) -> None:
        self.settings = settings
        self.service = service
        self.bind_host = settings.mobile.host if host is None else host
        try:
            address = ipaddress.ip_address(self.bind_host)
        except ValueError as exc:
            raise MobileError("mobile bind host must be a valid IP address") from exc
        if not settings.mobile.allow_lan and not address.is_loopback:
            raise MobileError(
                "mobile server must bind to loopback unless mobile.allow_lan is true"
            )
        if (
            settings.mobile.allow_lan
            and address.is_unspecified
            and not settings.mobile.allowed_origins
        ):
            raise MobileError(
                "mobile.allowed_origins is required when binding a wildcard LAN address"
            )
        self.bind_port = settings.mobile.port if port is None else int(port)
        if self.bind_port < 0 or self.bind_port > 65_535:
            raise MobileError("mobile port must be between 0 and 65535")
        self.auth = auth or AuthManager(settings.mobile, env=service.env)
        self.router: Router = build_router()
        try:
            self.httpd = _MobileHTTPServer(
                (self.bind_host, self.bind_port), MobileRequestHandler
            )
        except OSError as exc:
            raise MobileError(
                f"cannot bind mobile server to {self.bind_host}:{self.bind_port}: {exc}"
            ) from exc
        self.httpd.mobile = self
        self.port = int(self.httpd.server_address[1])
        self.security = RequestSecurity(
            settings.mobile, port=self.port, host=self.bind_host
        )
        self._closed = False

    @property
    def url(self) -> str:
        host = self.bind_host
        if host == "0.0.0.0":
            host = "127.0.0.1"
        elif host == "::":
            host = "::1"
        display = f"[{host}]" if ":" in host else host
        return f"http://{display}:{self.port}/"

    def serve_forever(self) -> None:
        self.httpd.serve_forever(poll_interval=0.2)

    def shutdown(self) -> None:
        if not self._closed:
            self.httpd.shutdown()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.httpd.server_close()
        finally:
            self.service.close()

    def static_response(self, path: str) -> Response | None:
        selected = _STATIC_FILES.get(path)
        if selected is None:
            return None
        filename, content_type = selected
        target = Path(__file__).parent / "static" / filename
        try:
            body = target.read_bytes()
        except OSError as exc:
            raise MobileError(f"mobile static asset is unavailable: {exc}") from exc
        return Response(body=body, content_type=content_type)

    def __enter__(self) -> "MobileServer":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class MobileRequestHandler(BaseHTTPRequestHandler):
    server_version = "mcai-mobile/0.1"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 15

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send_json_error(405, "method_not_allowed", "method not allowed")

    def do_HEAD(self) -> None:  # noqa: N802
        self._send_json_error(405, "method_not_allowed", "method not allowed")

    def do_PUT(self) -> None:  # noqa: N802
        self._send_json_error(405, "method_not_allowed", "method not allowed")

    def do_PATCH(self) -> None:  # noqa: N802
        self._send_json_error(405, "method_not_allowed", "method not allowed")

    def do_DELETE(self) -> None:  # noqa: N802
        self._send_json_error(405, "method_not_allowed", "method not allowed")

    def _handle(self, method: str) -> None:
        mobile: MobileServer = self.server.mobile  # type: ignore[attr-defined]
        try:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path) or "/"
            if not mobile.security.host_allowed(self.headers.get("Host")):
                raise ForbiddenError("host is not allowed", code="host_not_allowed")
            raw_body = b""
            if method == "POST":
                if not mobile.security.origin_allowed(self.headers.get("Origin")):
                    raise ForbiddenError(
                        "origin is not allowed", code="origin_not_allowed"
                    )
                self._require_json_content_type()
                raw_body = self._read_body(mobile.settings.mobile.request_body_limit)
            static = mobile.static_response(path) if method == "GET" else None
            if static is not None:
                response = static
            else:
                context = RequestContext(
                    service=mobile.service,
                    auth=mobile.auth,
                    security=mobile.security,
                    client_ip=self.client_address[0],
                    method=method,
                    path=path,
                    query=parse_qs(parsed.query, keep_blank_values=False),
                    headers=self.headers,
                    cookie_header=self.headers.get("Cookie"),
                    raw_body=raw_body,
                )
                response = mobile.router.dispatch(context)
        except ApiError as exc:
            self._send_json_error(exc.status, exc.code, str(exc))
            return
        except McaiError as exc:
            self._send_json_error(
                400,
                "operation_failed",
                redact_build_output(str(exc), mobile.service.env),
            )
            return
        except Exception:
            logger.error("unhandled mobile API error")
            self._send_json_error(
                500, "internal_error", "internal server error"
            )
            return
        self._send_response(response)

    def _require_json_content_type(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            raise UnsupportedMediaTypeError()

    def _read_body(self, limit: int) -> bytes:
        if self.headers.get("Transfer-Encoding"):
            raise ApiError("chunked request bodies are not supported")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError("Content-Length is required")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ApiError("Content-Length must be an integer") from exc
        if length < 0:
            raise ApiError("Content-Length must be non-negative")
        if length > limit:
            raise PayloadTooLargeError(
                f"request body exceeds the {limit}-byte limit"
            )
        data = self.rfile.read(length)
        if len(data) != length:
            raise ApiError("request body ended before Content-Length bytes")
        return data

    def _send_response(self, response: Response) -> None:
        mobile: MobileServer = self.server.mobile  # type: ignore[attr-defined]
        headers = dict(mobile.security.security_headers())
        headers.update(response.headers)
        self.send_response(response.status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD" and response.body:
            self.wfile.write(response.body)

    def _send_json_error(self, status: int, code: str, message: str) -> None:
        mobile: MobileServer = self.server.mobile  # type: ignore[attr-defined]
        response = Response.json(
            {
                "error": {
                    "code": code,
                    "message": redact_build_output(message, mobile.service.env),
                }
            },
            status=status,
        )
        try:
            self._send_response(response)
        except OSError:
            pass

    def log_message(self, format: str, *args: object) -> None:
        return
