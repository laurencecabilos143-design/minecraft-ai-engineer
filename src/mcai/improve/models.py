"""Structured records for planning, proposals, runs, and experiment memory."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _dict_tuple(value: Any) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(dict(item) for item in value if isinstance(item, dict))


def _str_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(str(item) for item in value)


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class FeatureSummary:
    category: str
    name: str
    kind: str
    file: str
    line: int
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "kind": self.kind,
            "file": self.file,
            "line": self.line,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FeatureSummary":
        return cls(
            category=str(data.get("category", "")),
            name=str(data.get("name", "")),
            kind=str(data.get("kind", "")),
            file=str(data.get("file", "")),
            line=_int(data.get("line")),
            detail=str(data.get("detail", "")),
        )


@dataclass(frozen=True)
class CodeExcerpt:
    path: str
    content: str
    truncated: bool = False
    sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "content": self.content,
            "truncated": self.truncated,
            "sha256": self.sha256,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CodeExcerpt":
        return cls(
            path=str(data.get("path", "")),
            content=str(data.get("content", "")),
            truncated=bool(data.get("truncated", False)),
            sha256=str(data.get("sha256", "")),
        )


@dataclass(frozen=True)
class ProjectUnderstanding:
    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    source_roots: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    mod_ids: tuple[str, ...] = ()
    features: tuple[FeatureSummary, ...] = ()
    resource_files: tuple[str, ...] = ()
    code_excerpts: tuple[CodeExcerpt, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "source_roots": list(self.source_roots),
            "dependencies": list(self.dependencies),
            "mod_ids": list(self.mod_ids),
            "features": [item.to_dict() for item in self.features],
            "resource_files": list(self.resource_files),
            "code_excerpts": [item.to_dict() for item in self.code_excerpts],
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectUnderstanding":
        return cls(
            project_name=str(data.get("project_name", "")),
            project_root=str(data.get("project_root", "")),
            loader=str(data.get("loader", "general")),
            minecraft_version=str(data.get("minecraft_version", "unknown")),
            loader_version=str(data.get("loader_version", "")),
            source_roots=_str_tuple(data.get("source_roots")),
            dependencies=_str_tuple(data.get("dependencies")),
            mod_ids=_str_tuple(data.get("mod_ids")),
            features=tuple(
                FeatureSummary.from_dict(item)
                for item in data.get("features", [])
                if isinstance(item, dict)
            ),
            resource_files=_str_tuple(data.get("resource_files")),
            code_excerpts=tuple(
                CodeExcerpt.from_dict(item)
                for item in data.get("code_excerpts", [])
                if isinstance(item, dict)
            ),
            warnings=_str_tuple(data.get("warnings")),
        )


@dataclass(frozen=True)
class ResearchSummary:
    query: str
    answer: str
    citations: tuple[dict[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()
    coverage: float = 0.0
    missing_concepts: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "answer": self.answer,
            "citations": list(self.citations),
            "warnings": list(self.warnings),
            "coverage": self.coverage,
            "missing_concepts": list(self.missing_concepts),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchSummary":
        coverage = data.get("coverage", 0.0)
        return cls(
            query=str(data.get("query", "")),
            answer=str(data.get("answer", "")),
            citations=_dict_tuple(data.get("citations")),
            warnings=_str_tuple(data.get("warnings")),
            coverage=float(coverage) if isinstance(coverage, (int, float)) else 0.0,
            missing_concepts=_str_tuple(data.get("missing_concepts")),
        )


@dataclass(frozen=True)
class ImprovementPlan:
    plan_id: str
    created_at: str
    goal: str
    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    understanding: ProjectUnderstanding
    research: ResearchSummary | None = None
    prior_experiments: tuple[dict[str, Any], ...] = ()
    steps: tuple[str, ...] = ()
    affected_files: tuple[str, ...] = ()
    expected_outcomes: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    verification_requirements: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    status: str = "planned"

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "goal": self.goal,
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "understanding": self.understanding.to_dict(),
            "research": self.research.to_dict() if self.research else None,
            "prior_experiments": list(self.prior_experiments),
            "steps": list(self.steps),
            "affected_files": list(self.affected_files),
            "expected_outcomes": list(self.expected_outcomes),
            "risks": list(self.risks),
            "verification_requirements": list(self.verification_requirements),
            "warnings": list(self.warnings),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImprovementPlan":
        understanding = data.get("understanding", {})
        if not isinstance(understanding, dict):
            understanding = {}
        research = data.get("research")
        return cls(
            plan_id=str(data.get("plan_id", "")),
            created_at=str(data.get("created_at", "")),
            goal=str(data.get("goal", "")),
            project_name=str(data.get("project_name", "")),
            project_root=str(data.get("project_root", "")),
            loader=str(data.get("loader", "general")),
            minecraft_version=str(data.get("minecraft_version", "unknown")),
            loader_version=str(data.get("loader_version", "")),
            understanding=ProjectUnderstanding.from_dict(understanding),
            research=ResearchSummary.from_dict(research) if isinstance(research, dict) else None,
            prior_experiments=_dict_tuple(data.get("prior_experiments")),
            steps=_str_tuple(data.get("steps")),
            affected_files=_str_tuple(data.get("affected_files")),
            expected_outcomes=_str_tuple(data.get("expected_outcomes")),
            risks=_str_tuple(data.get("risks")),
            verification_requirements=_str_tuple(data.get("verification_requirements")),
            warnings=_str_tuple(data.get("warnings")),
            status=str(data.get("status", "planned")),
        )

    def to_markdown(self) -> str:
        lines = [
            f"# Improvement plan {self.plan_id}",
            "",
            f"- Goal: {self.goal}",
            f"- Project: `{self.project_name}`",
            f"- Loader: `{self.loader}` {self.loader_version}".rstrip(),
            f"- Minecraft: `{self.minecraft_version}`",
            f"- Status: `{self.status}`",
            "",
            "## Project understanding",
            "",
        ]
        if self.understanding.features:
            for item in self.understanding.features:
                lines.append(
                    f"- [{item.category}] `{item.name}` ({item.kind}) at "
                    f"`{item.file}:{item.line}`"
                )
        else:
            lines.append("No biome, terrain, tree, or world-generation types were found.")
        if self.understanding.resource_files:
            lines.extend(("", "Resource candidates:", ""))
            lines.extend(f"- `{path}`" for path in self.understanding.resource_files)
        if self.affected_files:
            lines.extend(("", "## Affected files", ""))
            lines.extend(f"- `{path}`" for path in self.affected_files)
        if self.research:
            lines.extend(("", "## Research", "", self.research.answer.strip()))
            if self.research.citations:
                lines.extend(("", "### Citations", ""))
                for citation in self.research.citations:
                    lines.append(
                        f"- [{citation.get('index')}] {citation.get('title')} — "
                        f"{citation.get('url')}"
                    )
        if self.prior_experiments:
            lines.extend(("", "## Previous experiments", ""))
            for item in self.prior_experiments:
                lines.append(
                    f"- `{item.get('experiment_id', '')}`: {item.get('outcome', '')} — "
                    f"{item.get('goal', '')}"
                )
        lines.extend(("", "## Steps", ""))
        lines.extend(f"{index}. {step}" for index, step in enumerate(self.steps, start=1))
        lines.extend(("", "## Expected outcomes", ""))
        lines.extend(f"- {item}" for item in self.expected_outcomes)
        lines.extend(("", "## Risks", ""))
        lines.extend(f"- {item}" for item in self.risks)
        lines.extend(("", "## Verification requirements", ""))
        lines.extend(f"- {item}" for item in self.verification_requirements)
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        return "\n".join(lines).rstrip() + "\n"


@dataclass(frozen=True)
class FileChange:
    path: str
    content: str
    create: bool = False
    rationale: str = ""
    base_sha256: str = ""
    new_sha256: str = ""
    changed: bool = False
    diff: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "content": self.content,
            "create": self.create,
            "rationale": self.rationale,
            "base_sha256": self.base_sha256,
            "new_sha256": self.new_sha256,
            "changed": self.changed,
            "diff": self.diff,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FileChange":
        return cls(
            path=str(data.get("path", "")),
            content=str(data.get("content", "")),
            create=bool(data.get("create", False)),
            rationale=str(data.get("rationale", "")),
            base_sha256=str(data.get("base_sha256", "")),
            new_sha256=str(data.get("new_sha256", "")),
            changed=bool(data.get("changed", False)),
            diff=str(data.get("diff", "")),
        )


@dataclass(frozen=True)
class ImprovementProposal:
    proposal_id: str
    plan_id: str
    created_at: str
    summary: str
    changes: tuple[FileChange, ...] = ()
    provider: str = ""
    model: str = ""
    warnings: tuple[str, ...] = ()
    reviewed: bool = False
    reviewed_at: str = ""
    review_warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "summary": self.summary,
            "changes": [item.to_dict() for item in self.changes],
            "provider": self.provider,
            "model": self.model,
            "warnings": list(self.warnings),
            "reviewed": self.reviewed,
            "reviewed_at": self.reviewed_at,
            "review_warnings": list(self.review_warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImprovementProposal":
        return cls(
            proposal_id=str(data.get("proposal_id", "")),
            plan_id=str(data.get("plan_id", "")),
            created_at=str(data.get("created_at", "")),
            summary=str(data.get("summary", "")),
            changes=tuple(
                FileChange.from_dict(item)
                for item in data.get("changes", [])
                if isinstance(item, dict)
            ),
            provider=str(data.get("provider", "")),
            model=str(data.get("model", "")),
            warnings=_str_tuple(data.get("warnings")),
            reviewed=bool(data.get("reviewed", False)),
            reviewed_at=str(data.get("reviewed_at", "")),
            review_warnings=_str_tuple(data.get("review_warnings")),
        )

    def to_diff(self) -> str:
        parts = [item.diff for item in self.changes if item.diff]
        return "\n".join(parts)

    def to_markdown(self) -> str:
        lines = [
            f"# Improvement proposal {self.proposal_id}",
            "",
            f"- Plan: `{self.plan_id}`",
            f"- Summary: {self.summary}",
            f"- Reviewed: `{self.reviewed}`",
            f"- Provider: `{self.provider}` / `{self.model}`".rstrip(" /`"),
        ]
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        for change in self.changes:
            lines.extend(
                (
                    "",
                    f"## `{change.path}`",
                    "",
                    f"- Create: `{change.create}`",
                    f"- Changed: `{change.changed}`",
                    f"- Rationale: {change.rationale or 'not provided'}",
                )
            )
            if change.diff:
                lines.extend(("", "```diff", change.diff.rstrip(), "```"))
        return "\n".join(lines).rstrip() + "\n"


@dataclass(frozen=True)
class VisualEvaluation:
    status: str
    runtime_run_id: str = ""
    screenshots: tuple[str, ...] = ()
    reference_images: tuple[str, ...] = ()
    report_paths: tuple[str, ...] = ()
    measured: dict[str, Any] = field(default_factory=dict)
    estimates: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "runtime_run_id": self.runtime_run_id,
            "screenshots": list(self.screenshots),
            "reference_images": list(self.reference_images),
            "report_paths": list(self.report_paths),
            "measured": self.measured,
            "estimates": self.estimates,
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisualEvaluation":
        measured = data.get("measured", {})
        estimates = data.get("estimates", {})
        return cls(
            status=str(data.get("status", "not_run")),
            runtime_run_id=str(data.get("runtime_run_id", "")),
            screenshots=_str_tuple(data.get("screenshots")),
            reference_images=_str_tuple(data.get("reference_images")),
            report_paths=_str_tuple(data.get("report_paths")),
            measured=dict(measured) if isinstance(measured, dict) else {},
            estimates=dict(estimates) if isinstance(estimates, dict) else {},
            warnings=_str_tuple(data.get("warnings")),
            limitations=_str_tuple(data.get("limitations")),
        )


@dataclass(frozen=True)
class ExperimentRecord:
    experiment_id: str
    created_at: str
    updated_at: str
    goal: str
    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    plan_id: str = ""
    proposal_id: str = ""
    run_id: str = ""
    status: str = "recorded"
    files_changed: tuple[str, ...] = ()
    backups: tuple[str, ...] = ()
    build_results: tuple[dict[str, Any], ...] = ()
    runtime_results: dict[str, Any] = field(default_factory=dict)
    screenshot_references: tuple[str, ...] = ()
    vision_reports: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()
    successful_approaches: tuple[str, ...] = ()
    unsuccessful_approaches: tuple[str, ...] = ()
    outcome: str = ""
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "goal": self.goal,
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "plan_id": self.plan_id,
            "proposal_id": self.proposal_id,
            "run_id": self.run_id,
            "status": self.status,
            "files_changed": list(self.files_changed),
            "backups": list(self.backups),
            "build_results": list(self.build_results),
            "runtime_results": self.runtime_results,
            "screenshot_references": list(self.screenshot_references),
            "vision_reports": list(self.vision_reports),
            "problems": list(self.problems),
            "successful_approaches": list(self.successful_approaches),
            "unsuccessful_approaches": list(self.unsuccessful_approaches),
            "outcome": self.outcome,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentRecord":
        runtime_results = data.get("runtime_results", {})
        return cls(
            experiment_id=str(data.get("experiment_id", "")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            goal=str(data.get("goal", "")),
            project_name=str(data.get("project_name", "")),
            project_root=str(data.get("project_root", "")),
            loader=str(data.get("loader", "general")),
            minecraft_version=str(data.get("minecraft_version", "unknown")),
            loader_version=str(data.get("loader_version", "")),
            plan_id=str(data.get("plan_id", "")),
            proposal_id=str(data.get("proposal_id", "")),
            run_id=str(data.get("run_id", "")),
            status=str(data.get("status", "recorded")),
            files_changed=_str_tuple(data.get("files_changed")),
            backups=_str_tuple(data.get("backups")),
            build_results=_dict_tuple(data.get("build_results")),
            runtime_results=dict(runtime_results) if isinstance(runtime_results, dict) else {},
            screenshot_references=_str_tuple(data.get("screenshot_references")),
            vision_reports=_str_tuple(data.get("vision_reports")),
            problems=_str_tuple(data.get("problems")),
            successful_approaches=_str_tuple(data.get("successful_approaches")),
            unsuccessful_approaches=_str_tuple(data.get("unsuccessful_approaches")),
            outcome=str(data.get("outcome", "")),
            warnings=_str_tuple(data.get("warnings")),
        )

    def to_markdown(self) -> str:
        lines = [
            f"# Experiment {self.experiment_id}",
            "",
            f"- Goal: {self.goal}",
            f"- Project: `{self.project_name}`",
            f"- Loader: `{self.loader}` {self.loader_version}".rstrip(),
            f"- Minecraft: `{self.minecraft_version}`",
            f"- Outcome: `{self.outcome}`",
            f"- Status: `{self.status}`",
        ]
        if self.files_changed:
            lines.extend(("", "## Files changed", ""))
            lines.extend(f"- `{path}`" for path in self.files_changed)
        if self.backups:
            lines.extend(("", "## Backups", ""))
            lines.extend(f"- `{path}`" for path in self.backups)
        if self.build_results:
            lines.extend(("", "## Build results", ""))
            for item in self.build_results:
                lines.append(
                    f"- `{item.get('status', 'unknown')}`: exit "
                    f"{item.get('returncode', 'unknown')}, "
                    f"success={item.get('success', False)}"
                )
        if self.runtime_results:
            lines.extend(("", "## Runtime and visual results", ""))
            lines.append(f"- `{self.runtime_results}`")
        if self.vision_reports:
            lines.extend(("", "## Vision reports", ""))
            lines.extend(f"- `{path}`" for path in self.vision_reports)
        if self.problems:
            lines.extend(("", "## Problems", ""))
            lines.extend(f"- {item}" for item in self.problems)
        if self.successful_approaches:
            lines.extend(("", "## Successful approaches", ""))
            lines.extend(f"- {item}" for item in self.successful_approaches)
        if self.unsuccessful_approaches:
            lines.extend(("", "## Unsuccessful approaches", ""))
            lines.extend(f"- {item}" for item in self.unsuccessful_approaches)
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        return "\n".join(lines).rstrip() + "\n"


@dataclass(frozen=True)
class ImprovementRun:
    run_id: str
    created_at: str
    updated_at: str
    goal: str
    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    status: str = "running"
    outcome: str = ""
    phase: str = "understand"
    plan_id: str = ""
    proposal_id: str = ""
    experiment_id: str = ""
    iterations: int = 0
    max_iterations: int = 3
    build_reports: tuple[dict[str, Any], ...] = ()
    visual_evaluation: dict[str, Any] | None = None
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    approval_required: bool = False
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "goal": self.goal,
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "status": self.status,
            "outcome": self.outcome,
            "phase": self.phase,
            "plan_id": self.plan_id,
            "proposal_id": self.proposal_id,
            "experiment_id": self.experiment_id,
            "iterations": self.iterations,
            "max_iterations": self.max_iterations,
            "build_reports": list(self.build_reports),
            "visual_evaluation": self.visual_evaluation,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "approval_required": self.approval_required,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImprovementRun":
        visual = data.get("visual_evaluation")
        return cls(
            run_id=str(data.get("run_id", "")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            goal=str(data.get("goal", "")),
            project_name=str(data.get("project_name", "")),
            project_root=str(data.get("project_root", "")),
            loader=str(data.get("loader", "general")),
            minecraft_version=str(data.get("minecraft_version", "unknown")),
            loader_version=str(data.get("loader_version", "")),
            status=str(data.get("status", "running")),
            outcome=str(data.get("outcome", "")),
            phase=str(data.get("phase", "understand")),
            plan_id=str(data.get("plan_id", "")),
            proposal_id=str(data.get("proposal_id", "")),
            experiment_id=str(data.get("experiment_id", "")),
            iterations=_int(data.get("iterations")),
            max_iterations=_int(data.get("max_iterations"), 3),
            build_reports=_dict_tuple(data.get("build_reports")),
            visual_evaluation=dict(visual) if isinstance(visual, dict) else None,
            errors=_str_tuple(data.get("errors")),
            warnings=_str_tuple(data.get("warnings")),
            approval_required=bool(data.get("approval_required", False)),
            started_at=str(data.get("started_at", "")),
            finished_at=str(data.get("finished_at", "")),
        )

    def to_markdown(self) -> str:
        lines = [
            f"# Improvement run {self.run_id}",
            "",
            f"- Goal: {self.goal}",
            f"- Project: `{self.project_name}`",
            f"- Status: `{self.status}`",
            f"- Outcome: `{self.outcome}`",
            f"- Phase: `{self.phase}`",
            f"- Iterations: `{self.iterations}/{self.max_iterations}`",
            f"- Plan: `{self.plan_id}`",
            f"- Proposal: `{self.proposal_id}`",
            f"- Experiment: `{self.experiment_id}`",
            f"- Approval required: `{self.approval_required}`",
        ]
        if self.errors:
            lines.extend(("", "## Errors", ""))
            lines.extend(f"- {item}" for item in self.errors)
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        if self.build_reports:
            lines.extend(("", "## Build reports", ""))
            for item in self.build_reports:
                lines.append(
                    f"- `{item.get('status', 'unknown')}`: exit "
                    f"{item.get('returncode', 'unknown')}, "
                    f"success={item.get('success', False)}"
                )
        if self.visual_evaluation:
            lines.extend(("", "## Visual evaluation", ""))
            lines.append(f"- `{self.visual_evaluation}`")
        return "\n".join(lines).rstrip() + "\n"
