"""Typed routing and JSON handlers for the mobile control API."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Pattern

from .auth import AuthManager
from .errors import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
)
from .models import (
    ApprovalRequest,
    LoginRequest,
    RejectionRequest,
    Session,
    TaskSubmission,
)
from .security import RequestSecurity
from .service import MobileService

RouteHandler = Callable[["RequestContext", "re.Match[str]"], "Response"]


@dataclass(frozen=True)
class Response:
    status: int = 200
    body: bytes = b""
    content_type: str = "application/json; charset=utf-8"
    headers: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def json(
        cls,
        payload: Any,
        *,
        status: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> "Response":
        return cls(
            status=status,
            body=json.dumps(
                payload, ensure_ascii=False, sort_keys=True, default=str
            ).encode("utf-8"),
            headers=headers or {},
        )


@dataclass
class RequestContext:
    service: MobileService
    auth: AuthManager
    security: RequestSecurity
    client_ip: str
    method: str
    path: str
    query: Mapping[str, list[str]]
    headers: Mapping[str, str]
    cookie_header: str | None
    raw_body: bytes = b""
    session: Session | None = None

    def header(self, name: str) -> str | None:
        return self.headers.get(name)

    def json(self) -> dict[str, Any]:
        if not self.raw_body:
            return {}
        try:
            data = json.loads(self.raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(f"request body is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ApiError("request body must be a JSON object")
        return data

    def limit(self, default: int, maximum: int = 200) -> int:
        values = self.query.get("limit")
        if not values:
            return default
        try:
            value = int(values[0])
        except (TypeError, ValueError) as exc:
            raise ApiError("limit must be an integer") from exc
        if value < 1 or value > maximum:
            raise ApiError(f"limit must be between 1 and {maximum}")
        return value


@dataclass(frozen=True)
class Route:
    method: str
    pattern: Pattern[str]
    handler: RouteHandler
    auth_required: bool = True
    csrf_required: bool = False
    login: bool = False


class Router:
    def __init__(self, routes: list[Route]) -> None:
        self.routes = routes

    def dispatch(self, context: RequestContext) -> Response:
        selected: Route | None = None
        match: re.Match[str] | None = None
        path_matched = False
        for route in self.routes:
            candidate = route.pattern.fullmatch(context.path)
            if candidate is None:
                continue
            path_matched = True
            if route.method != context.method:
                continue
            selected = route
            match = candidate
            break
        if selected is None or match is None:
            if path_matched:
                raise ApiError("method not allowed", status=405, code="method_not_allowed")
            raise NotFoundError("route not found")

        decision = context.security.allow_request(
            context.client_ip, login=selected.login
        )
        if not decision.allowed:
            raise RateLimitError(
                f"rate limit exceeded; retry after {decision.retry_after} seconds"
            )

        if selected.auth_required:
            session = context.auth.authenticate(context.cookie_header)
            if session is None:
                raise AuthenticationError()
            context.session = session
        if selected.csrf_required:
            if context.session is None or not context.auth.validate_csrf(
                context.session, context.header("X-CSRF-Token")
            ):
                raise ForbiddenError(
                    "CSRF token is missing or invalid", code="csrf_failed"
                )
        return selected.handler(context, match)


def _health(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json({"status": "ok", "service": "mcai-mobile"})


def _login(context: RequestContext, match: re.Match[str]) -> Response:
    request = LoginRequest.from_dict(context.json())
    session = context.auth.login(request.token)
    if session is None:
        raise AuthenticationError("invalid token")
    return Response.json(
        {
            "authenticated": True,
            "csrf_token": session.csrf_token,
            "expires_in": int(session.expires_at - session.created_at),
        },
        headers={"Set-Cookie": context.auth.session_cookie(session)},
    )


def _logout(context: RequestContext, match: re.Match[str]) -> Response:
    context.auth.logout(context.session)
    return Response.json(
        {"authenticated": False},
        headers={"Set-Cookie": context.auth.clear_cookie()},
    )


def _session(context: RequestContext, match: re.Match[str]) -> Response:
    session = context.session
    if session is None:
        raise AuthenticationError()
    return Response.json(
        {
            "authenticated": True,
            "csrf_token": session.csrf_token,
            "expires_in": int(session.expires_at - session.created_at),
        }
    )


def _dashboard(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.dashboard())


def _project(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        {
            "project": context.service.project_summary(),
            "repository": context.service.git_status().to_dict(),
        }
    )


def _tasks(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.list_tasks(limit=context.limit(50)))


def _submit_task(context: RequestContext, match: re.Match[str]) -> Response:
    submission = TaskSubmission.from_dict(context.json())
    return Response.json(
        {"task": context.service.submit_task(submission)}, status=202
    )


def _task(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json({"task": context.service.get_task(match.group("task_id"))})


def _proposals(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.list_proposals(limit=context.limit(50)))


def _proposal(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        context.service.get_proposal(match.group("proposal_id"))
    )


def _approve_proposal(context: RequestContext, match: re.Match[str]) -> Response:
    request = ApprovalRequest.from_dict(context.json())
    return Response.json(
        context.service.approve_proposal(
            match.group("proposal_id"), note=request.note
        )
    )


def _reject_proposal(context: RequestContext, match: re.Match[str]) -> Response:
    request = RejectionRequest.from_dict(context.json())
    return Response.json(
        context.service.reject_proposal(
            match.group("proposal_id"), note=request.note
        )
    )


def _build(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.build_status())


def _build_reports(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.list_build_reports(limit=context.limit(20)))


def _build_report(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        context.service.get_build_report(match.group("report_id"))
    )


def _runtime(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.runtime_status())


def _runtime_runs(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.list_runtime_runs(limit=context.limit(50)))


def _runtime_run(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.get_runtime_run(match.group("run_id")))


def _screenshots(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(context.service.list_screenshots(limit=context.limit(100)))


def _screenshot(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        context.service.get_screenshot(match.group("screenshot_id"))
    )


def _screenshot_image(context: RequestContext, match: re.Match[str]) -> Response:
    data, content_type = context.service.read_screenshot(
        match.group("screenshot_id")
    )
    return Response(
        body=data,
        content_type=content_type,
        headers={"Content-Disposition": "inline"},
    )


def _experiments(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        {"experiments": context.service.list_experiments(limit=context.limit(20))}
    )


def _experiment(context: RequestContext, match: re.Match[str]) -> Response:
    return Response.json(
        {"experiment": context.service.get_experiment(match.group("experiment_id"))}
    )


def build_router() -> Router:
    ident = r"(?P<{name}>[A-Za-z0-9][A-Za-z0-9_.-]{{0,127}})"
    routes = [
        Route("GET", re.compile(r"^/api/health$"), _health, auth_required=False),
        Route(
            "POST",
            re.compile(r"^/api/auth/login$"),
            _login,
            auth_required=False,
            login=True,
        ),
        Route("POST", re.compile(r"^/api/auth/logout$"), _logout, csrf_required=True),
        Route("GET", re.compile(r"^/api/auth/session$"), _session),
        Route("GET", re.compile(r"^/api/dashboard$"), _dashboard),
        Route("GET", re.compile(r"^/api/project$"), _project),
        Route("GET", re.compile(r"^/api/tasks$"), _tasks),
        Route("POST", re.compile(r"^/api/tasks$"), _submit_task, csrf_required=True),
        Route(
            "GET",
            re.compile(r"^/api/tasks/" + ident.format(name="task_id") + r"$"),
            _task,
        ),
        Route("GET", re.compile(r"^/api/proposals$"), _proposals),
        Route(
            "GET",
            re.compile(r"^/api/proposals/" + ident.format(name="proposal_id") + r"$"),
            _proposal,
        ),
        Route(
            "POST",
            re.compile(
                r"^/api/proposals/"
                + ident.format(name="proposal_id")
                + r"/approve$"
            ),
            _approve_proposal,
            csrf_required=True,
        ),
        Route(
            "POST",
            re.compile(
                r"^/api/proposals/"
                + ident.format(name="proposal_id")
                + r"/reject$"
            ),
            _reject_proposal,
            csrf_required=True,
        ),
        Route("GET", re.compile(r"^/api/build$"), _build),
        Route("GET", re.compile(r"^/api/build/reports$"), _build_reports),
        Route(
            "GET",
            re.compile(r"^/api/build/reports/" + ident.format(name="report_id") + r"$"),
            _build_report,
        ),
        Route("GET", re.compile(r"^/api/runtime$"), _runtime),
        Route("GET", re.compile(r"^/api/runtime/runs$"), _runtime_runs),
        Route(
            "GET",
            re.compile(r"^/api/runtime/runs/" + ident.format(name="run_id") + r"$"),
            _runtime_run,
        ),
        Route("GET", re.compile(r"^/api/screenshots$"), _screenshots),
        Route(
            "GET",
            re.compile(
                r"^/api/screenshots/"
                r"(?P<screenshot_id>[A-Za-z0-9][A-Za-z0-9_.-]{0,127}:\d{1,6})$"
            ),
            _screenshot,
        ),
        Route(
            "GET",
            re.compile(
                r"^/api/screenshots/"
                r"(?P<screenshot_id>[A-Za-z0-9][A-Za-z0-9_.-]{0,127}:\d{1,6})/image$"
            ),
            _screenshot_image,
        ),
        Route("GET", re.compile(r"^/api/experiments$"), _experiments),
        Route(
            "GET",
            re.compile(
                r"^/api/experiments/" + ident.format(name="experiment_id") + r"$"
            ),
            _experiment,
        ),
    ]
    return Router(routes)
