"""Typed request, task, session, and gallery models for the mobile API."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from mcai.errors import MobileError

TASK_KINDS = ("inspect", "improve", "build")
TASK_STATUSES = (
    "queued",
    "running",
    "awaiting_approval",
    "completed",
    "failed",
    "blocked",
)
_MAX_GOAL_CHARS = 2000
_MAX_NOTE_CHARS = 500


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def new_task_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"task-{stamp}-{secrets.token_hex(4)}"


def _mapping(value: Any, kind: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise MobileError(f"{kind} must be a JSON object")
    return dict(value)


def _string(
    value: Any,
    name: str,
    *,
    required: bool = False,
    max_chars: int = _MAX_GOAL_CHARS,
) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise MobileError(f"{name} must be a string")
    text = value.strip()
    if required and not text:
        raise MobileError(f"{name} must not be empty")
    if len(text) > max_chars:
        raise MobileError(f"{name} must be at most {max_chars} characters")
    if "\x00" in text or "\r" in text:
        raise MobileError(f"{name} contains unsupported control characters")
    return text


def _boolean(value: Any, name: str, *, default: bool = False) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise MobileError(f"{name} must be a boolean")
    return value


@dataclass(frozen=True)
class LoginRequest:
    token: str

    @classmethod
    def from_dict(cls, data: Any) -> "LoginRequest":
        raw = _mapping(data, "login request")
        token = _string(raw.get("token"), "token", required=True, max_chars=512)
        return cls(token=token)


@dataclass(frozen=True)
class TaskSubmission:
    kind: str
    goal: str = ""
    approve: bool = False

    @classmethod
    def from_dict(cls, data: Any) -> "TaskSubmission":
        raw = _mapping(data, "task submission")
        kind = _string(raw.get("kind"), "kind", required=True, max_chars=32).lower()
        if kind not in TASK_KINDS:
            raise MobileError(f"kind must be one of: {', '.join(TASK_KINDS)}")
        goal = _string(raw.get("goal"), "goal", max_chars=_MAX_GOAL_CHARS)
        if kind == "improve" and not goal:
            raise MobileError("goal must not be empty for an improve task")
        if kind == "inspect" and not goal:
            goal = "Inspect the existing Minecraft mod project"
        if kind == "build" and not goal:
            goal = "Run the allowlisted Gradle build task"
        approve = _boolean(raw.get("approve"), "approve")
        if kind == "build" and not approve:
            raise MobileError("build tasks require explicit approve=true")
        if kind != "build" and approve:
            raise MobileError(
                "approve is only valid for build tasks; source changes are approved "
                "through proposal review"
            )
        return cls(kind=kind, goal=goal, approve=approve)


@dataclass(frozen=True)
class ApprovalRequest:
    note: str = ""

    @classmethod
    def from_dict(cls, data: Any) -> "ApprovalRequest":
        raw = _mapping(data, "approval request")
        if raw.get("approve") is not True:
            raise MobileError("explicit approve=true is required")
        note = _string(raw.get("note"), "note", max_chars=_MAX_NOTE_CHARS)
        return cls(note=note)


@dataclass(frozen=True)
class RejectionRequest:
    note: str = ""

    @classmethod
    def from_dict(cls, data: Any) -> "RejectionRequest":
        raw = _mapping(data, "rejection request")
        note = _string(raw.get("note"), "note", max_chars=_MAX_NOTE_CHARS)
        return cls(note=note)


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    kind: str
    goal: str
    status: str = "queued"
    phase: str = "queued"
    created_at: str = field(default_factory=now_iso)
    started_at: str = ""
    finished_at: str = ""
    proposal_id: str = ""
    run_id: str = ""
    experiment_id: str = ""
    build_report_id: str = ""
    error: str = ""
    warnings: tuple[str, ...] = ()
    result: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "kind": self.kind,
            "goal": self.goal,
            "status": self.status,
            "phase": self.phase,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "proposal_id": self.proposal_id,
            "run_id": self.run_id,
            "experiment_id": self.experiment_id,
            "build_report_id": self.build_report_id,
            "error": self.error,
            "warnings": list(self.warnings),
            "result": self.result,
        }


@dataclass(frozen=True)
class TaskOutcome:
    status: str
    phase: str = "finished"
    proposal_id: str = ""
    run_id: str = ""
    experiment_id: str = ""
    build_report_id: str = ""
    error: str = ""
    warnings: tuple[str, ...] = ()
    result: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Session:
    session_id: str
    csrf_token: str
    created_at: float
    expires_at: float

    def expired(self, now: float) -> bool:
        return now >= self.expires_at


@dataclass(frozen=True)
class GitStatus:
    available: bool
    branch: str = ""
    commit: str = ""
    dirty: bool | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "branch": self.branch,
            "commit": self.commit,
            "dirty": self.dirty,
            "error": self.error,
        }


@dataclass(frozen=True)
class DecisionRecord:
    proposal_id: str
    decision: str
    decided_at: str
    note: str = ""
    experiment_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "decision": self.decision,
            "decided_at": self.decided_at,
            "note": self.note,
            "experiment_id": self.experiment_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DecisionRecord":
        return cls(
            proposal_id=str(data.get("proposal_id", "")),
            decision=str(data.get("decision", "")),
            decided_at=str(data.get("decided_at", "")),
            note=str(data.get("note", "")),
            experiment_id=str(data.get("experiment_id", "")),
        )


@dataclass(frozen=True)
class ScreenshotItem:
    screenshot_id: str
    run_id: str
    path: str
    captured_at: str
    source: str
    sha256: str
    width: int
    height: int
    size_bytes: int
    side: str
    loader: str
    minecraft_version: str
    loader_version: str
    vision_report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "screenshot_id": self.screenshot_id,
            "run_id": self.run_id,
            "path": self.path,
            "captured_at": self.captured_at,
            "source": self.source,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "size_bytes": self.size_bytes,
            "side": self.side,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "vision_report_path": self.vision_report_path,
            "image_url": f"/api/screenshots/{self.screenshot_id}/image",
            "detail_url": f"/api/screenshots/{self.screenshot_id}",
        }
