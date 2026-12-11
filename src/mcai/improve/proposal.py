"""Review, validate, and apply focused source proposals."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mcai.config import Settings
from mcai.errors import ImprovementError, ImprovementUnavailable, LLMError
from mcai.llm import ChatMessage, LLMProvider, create_llm_provider
from mcai.project.editing import EditResult, ProjectEditor, unified_diff
from mcai.project.models import ProjectInfo

from .models import (
    FileChange,
    ImprovementPlan,
    ImprovementProposal,
)

_MAX_PATH_LENGTH = 512
_MAX_RATIONALE_CHARS = 2000
_SOURCE_SUFFIXES = frozenset({".java"})
_RESOURCE_SUFFIXES = frozenset({".json", ".toml", ".properties", ".mcmeta"})
_BUILD_FILES = frozenset({"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "gradle.properties"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _new_proposal_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"proposal-{stamp}"


def _validate_path(path: str) -> str:
    if not isinstance(path, str) or not path.strip():
        raise ImprovementError("proposal change path must not be empty")
    if len(path) > _MAX_PATH_LENGTH:
        raise ImprovementError("proposal change path is too long")
    if "\\" in path or "\x00" in path:
        raise ImprovementError("proposal change paths must use forward slashes and no NUL")
    raw = Path(path)
    if raw.is_absolute() or any(part == ".." for part in raw.parts):
        raise ImprovementError("proposal change paths must be project-relative")
    return raw.as_posix()


def _allowed_scope(path: str, project: ProjectInfo, settings: Settings) -> bool:
    normalized = path.replace("\\", "/")
    if normalized.startswith((".mcai/", "build/", ".git/")):
        return False
    suffixes = Path(normalized).suffix.lower()
    if suffixes in _SOURCE_SUFFIXES:
        roots = tuple(root.rstrip("/") for root in project.source_roots) or ("src/main/java",)
        return any(normalized == root or normalized.startswith(root + "/") for root in roots)
    if suffixes in _RESOURCE_SUFFIXES:
        return normalized.startswith("src/main/resources/")
    if normalized in _BUILD_FILES:
        return settings.improve.allow_build_file_changes
    return False


def _validate_change(change: FileChange, project: ProjectInfo, settings: Settings) -> FileChange:
    path = _validate_path(change.path)
    if not _allowed_scope(path, project, settings):
        raise ImprovementError(
            f"proposal change is outside the allowed Java/resource scope: {path}"
        )
    if not change.content:
        raise ImprovementError(f"proposal change is empty: {path}")
    if len(change.content.encode("utf-8")) > settings.improve.max_change_bytes:
        raise ImprovementError(f"proposal change is too large: {path}")
    rationale = change.rationale[: _MAX_RATIONALE_CHARS]
    return FileChange(
        path=path,
        content=change.content,
        create=bool(change.create),
        rationale=rationale,
    )


def review_proposal(
    plan: ImprovementPlan,
    proposal: ImprovementProposal,
    *,
    project: ProjectInfo,
    editor: ProjectEditor,
    settings: Settings,
) -> ImprovementProposal:
    """Validate a proposal and attach current base hashes and diffs."""
    if not proposal.changes:
        raise ImprovementError("proposal contains no file changes")
    if len(proposal.changes) > settings.improve.max_changed_files:
        raise ImprovementError(
            f"proposal changes {len(proposal.changes)} files; "
            f"improve.max_changed_files is {settings.improve.max_changed_files}"
        )
    seen: set[str] = set()
    reviewed: list[FileChange] = []
    warnings: list[str] = []
    total_bytes = 0
    for change in proposal.changes:
        validated = _validate_change(change, project, settings)
        if validated.path in seen:
            raise ImprovementError(f"proposal changes the same file twice: {validated.path}")
        seen.add(validated.path)
        total_bytes += len(validated.content.encode("utf-8"))
        if total_bytes > settings.improve.max_change_bytes:
            raise ImprovementError("proposal total content exceeds improve.max_change_bytes")
        target = editor.resolve(validated.path, must_exist=not validated.create)
        exists = target.exists()
        if validated.create and exists:
            raise ImprovementError(f"proposal wants to create an existing file: {validated.path}")
        if not validated.create and not exists:
            raise ImprovementError(f"proposal file does not exist: {validated.path}")
        old = editor.read(validated.path) if exists else ""
        diff = unified_diff(old, validated.content, validated.path)
        if validated.path not in plan.affected_files:
            warnings.append(
                f"Changed file was not listed in the plan's affected files: {validated.path}"
            )
        reviewed.append(
            FileChange(
                path=validated.path,
                content=validated.content,
                create=validated.create,
                rationale=validated.rationale,
                base_sha256=_sha256(old),
                new_sha256=_sha256(validated.content),
                changed=old != validated.content,
                diff=diff,
            )
        )
    if not any(item.changed for item in reviewed):
        raise ImprovementError("proposal does not change any file")
    return ImprovementProposal(
        proposal_id=proposal.proposal_id or _new_proposal_id(),
        plan_id=plan.plan_id,
        created_at=proposal.created_at or _now(),
        summary=proposal.summary,
        changes=tuple(reviewed),
        provider=proposal.provider,
        model=proposal.model,
        warnings=proposal.warnings,
        reviewed=True,
        reviewed_at=_now(),
        review_warnings=tuple(dict.fromkeys((*proposal.review_warnings, *warnings))),
    )


def apply_proposal(
    proposal: ImprovementProposal,
    *,
    project: ProjectInfo,
    editor: ProjectEditor,
    approve: bool = False,
    settings: Settings | None = None,
) -> tuple[EditResult, ...]:
    """Apply a reviewed proposal as one transaction with rollback on failure."""
    if not approve:
        raise ImprovementError(
            "refusing to write source without explicit approval; re-run with --approve"
        )
    if not proposal.reviewed:
        raise ImprovementError("proposal must be reviewed before it can be applied")
    if not proposal.changes:
        raise ImprovementError("proposal contains no file changes")
    selected_settings = settings or Settings()
    if len(proposal.changes) > selected_settings.improve.max_changed_files:
        raise ImprovementError(
            f"proposal changes {len(proposal.changes)} files; "
            f"improve.max_changed_files is {selected_settings.improve.max_changed_files}"
        )

    # Revalidate scope, limits, and every base hash before writing so a tampered
    # proposal or concurrent user edit can never be written silently.
    total_bytes = 0
    for change in proposal.changes:
        validated = _validate_change(change, project, selected_settings)
        total_bytes += len(validated.content.encode("utf-8"))
        if total_bytes > selected_settings.improve.max_change_bytes:
            raise ImprovementError("proposal total content exceeds improve.max_change_bytes")
        target = editor.resolve(change.path, must_exist=not change.create)
        exists = target.exists()
        if change.create and exists:
            raise ImprovementError(
                f"source changed since review; refusing to overwrite {change.path}"
            )
        if not change.create and not exists:
            raise ImprovementError(
                f"source changed since review; file is missing: {change.path}"
            )
        current = editor.read(change.path) if exists else ""
        if _sha256(current) != change.base_sha256:
            raise ImprovementError(
                f"source changed since review; refusing to overwrite {change.path}"
            )

    applied: list[EditResult] = []
    try:
        for change in proposal.changes:
            applied.append(
                editor.apply(
                    change.path,
                    change.content,
                    create=change.create,
                    approve=True,
                )
            )
    except Exception as exc:
        rollback_errors: list[str] = []
        for result in reversed(applied):
            if result.backup:
                try:
                    editor.rollback(result.backup, approve=True)
                except Exception as rollback_exc:
                    rollback_errors.append(f"{result.path}: {rollback_exc}")
        detail = f"; rollback errors: {', '.join(rollback_errors)}" if rollback_errors else ""
        raise ImprovementError(f"proposal apply failed and was rolled back: {exc}{detail}") from exc
    return tuple(applied)


def rollback_backups(
    editor: ProjectEditor,
    backups: Sequence[str],
    *,
    approve: bool = False,
) -> tuple[EditResult, ...]:
    if not approve:
        raise ImprovementError(
            "refusing to roll back source without explicit approval; re-run with --approve"
        )
    if not backups:
        raise ImprovementError("experiment has no recorded backups")
    results: list[EditResult] = []
    errors: list[str] = []
    for backup in reversed(tuple(backups)):
        try:
            results.append(editor.rollback(backup, approve=True))
        except Exception as exc:
            errors.append(f"{backup}: {exc}")
    if errors:
        raise ImprovementError("rollback was incomplete: " + "; ".join(errors))
    return tuple(results)


class ImprovementProposalGenerator:
    """Generate a proposal with a configured LLM; never invent one silently."""

    def __init__(
        self,
        settings: Settings,
        *,
        llm: LLMProvider | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.settings = settings
        self.env = os.environ if env is None else env
        self.llm = llm
        self.error = ""
        if self.llm is None:
            try:
                self.llm = create_llm_provider(settings.llm, env=self.env)
            except LLMError as exc:
                self.error = str(exc)

    @property
    def available(self) -> bool:
        return self.llm is not None

    def generate(
        self,
        plan: ImprovementPlan,
        *,
        previous_build: Any | None = None,
        previous_research: dict[str, Any] | None = None,
    ) -> ImprovementProposal:
        if self.llm is None:
            raise ImprovementUnavailable(
                self.error or "no LLM provider is configured; set [llm].provider"
            )
        prompt = _build_prompt(plan, previous_build, previous_research)
        raw = self.llm.complete(
            (
                ChatMessage(
                    role="system",
                    content=(
                        "You are a Minecraft Java mod engineer. Return only valid JSON. "
                        "Use the exact Minecraft/loader version in the plan. Never assume "
                        "an API is compatible across versions. Do not invent symbols. "
                        "Only propose focused changes under src/main/java or "
                        "src/main/resources. Never include secrets or API keys."
                    ),
                ),
                ChatMessage(role="user", content=prompt),
            ),
            max_tokens=self.settings.llm.max_tokens,
            temperature=self.settings.llm.temperature,
        )
        data = _extract_json(raw)
        changes_data = data.get("changes")
        if not isinstance(changes_data, list) or not changes_data:
            raise ImprovementError("LLM proposal did not contain a non-empty changes list")
        changes: list[FileChange] = []
        for item in changes_data:
            if not isinstance(item, dict):
                raise ImprovementError("LLM proposal change is not a JSON object")
            path = item.get("path")
            content = item.get("content")
            if not isinstance(path, str) or not isinstance(content, str):
                raise ImprovementError("LLM proposal change needs string path and content")
            changes.append(
                FileChange(
                    path=path,
                    content=content,
                    create=bool(item.get("create", False)),
                    rationale=str(item.get("rationale", "")),
                )
            )
        return ImprovementProposal(
            proposal_id=_new_proposal_id(),
            plan_id=plan.plan_id,
            created_at=_now(),
            summary=str(data.get("summary", "")).strip() or "Proposed focused source changes.",
            changes=tuple(changes),
            provider=self.llm.name,
            model=self.llm.model,
            warnings=(),
        )


def _extract_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ImprovementError("LLM proposal did not contain a JSON object")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ImprovementError(f"LLM proposal is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ImprovementError("LLM proposal JSON must be an object")
    return data


def _build_prompt(
    plan: ImprovementPlan,
    previous_build: Any | None,
    previous_research: dict[str, Any] | None,
) -> str:
    lines = [
        "Create a focused source-change proposal for this Minecraft mod improvement plan.",
        "",
        f"Goal: {plan.goal}",
        f"Project: {plan.project_name}",
        f"Loader: {plan.loader} {plan.loader_version}".rstrip(),
        f"Minecraft: {plan.minecraft_version}",
        "",
        "Affected files identified by project inspection:",
    ]
    lines.extend(f"- {path}" for path in plan.affected_files)
    if plan.understanding.code_excerpts:
        lines.extend(("", "Relevant source excerpts:"))
        for excerpt in plan.understanding.code_excerpts:
            lines.extend(
                (
                    "",
                    f"--- {excerpt.path} (sha256 {excerpt.sha256}, truncated={excerpt.truncated}) ---",
                    excerpt.content,
                    "--- end excerpt ---",
                )
            )
    if plan.research:
        lines.extend(
            (
                "",
                "Cited research:",
                plan.research.answer.strip(),
            )
        )
        for citation in plan.research.citations:
            lines.append(f"- {citation.get('title')} — {citation.get('url')}")
    if plan.prior_experiments:
        lines.extend(("", "Prior experiments:"))
        for item in plan.prior_experiments:
            lines.append(
                f"- {item.get('experiment_id')}: {item.get('outcome')} — "
                f"{item.get('goal')}"
            )
    if previous_build is not None:
        lines.extend(("", "Previous build result:"))
        if hasattr(previous_build, "to_dict"):
            lines.append(json.dumps(previous_build.to_dict(), indent=2, sort_keys=True))
        else:
            lines.append(str(previous_build))
    if previous_research:
        lines.extend(
            (
                "",
                "Research for the previous build failure:",
                str(previous_research.get("answer", "")),
            )
        )
    lines.extend(
        (
            "",
            "Return exactly one JSON object with this shape:",
            '{"summary": "short summary", "changes": ['
            '{"path": "project/relative/path.java", "content": "complete file content", '
            '"create": false, "rationale": "why this change is needed"}]}',
            "",
            "Rules:",
            "- Provide complete replacement content for each file, not a patch.",
            "- Keep the change focused on the goal; do not modify unrelated files.",
            "- Use only APIs supported by the exact Minecraft/loader version and cited sources.",
            "- Do not include secrets, tokens, API keys, or environment values.",
            "- If the available evidence is insufficient, return an empty changes list and "
            "explain the missing evidence in summary; do not fabricate a successful build.",
        )
    )
    return "\n".join(lines)
