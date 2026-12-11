"""Integration layer between the mobile API and Phases 0–7 services."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from mcai.build.models import BuildReport
from mcai.build.redaction import redact_build_output
from mcai.build.service import BuildService
from mcai.config import Settings
from mcai.config.secrets import redact_mapping
from mcai.errors import (
    BuildError,
    McaiError,
    MobileError,
    RuntimeFailure,
    VisionError,
)
from mcai.improve.loop import ImprovementService
from mcai.improve.models import (
    ExperimentRecord,
    ImprovementPlan,
    ImprovementRun,
)
from mcai.improve.repository import ImprovementRepository
from mcai.project.detection import inspect_project
from mcai.project.models import ProjectInfo
from mcai.runtime.evidence import collect_evidence
from mcai.runtime.models import RuntimeRun
from mcai.runtime.service import RuntimeService
from mcai.vision.images import load_image
from mcai.vision.report import VisionReport
from mcai.vision.runtime import RuntimeScreenshot, runtime_screenshots_from_dir
from mcai.vision.service import VisionService

from .errors import ConflictError, NotFoundError
from .models import (
    DecisionRecord,
    GitStatus,
    ScreenshotItem,
    TaskOutcome,
    TaskRecord,
    TaskSubmission,
    now_iso,
)
from .store import MobileStore
from .tasks import TaskManager

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MAX_REPORT_LOG_CHARS = 20_000
_MAX_REPORT_LOG_BYTES = 2_000_000
_MAX_SCREENSHOT_BYTES = 25_000_000
_MAX_LISTED_RUNS = 50
_MAX_LISTED_PROPOSALS = 50


def _redact_value(value: Any, env: Mapping[str, str]) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _redact_value(item, env)
            for key, item in redact_mapping(value).items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_value(item, env) for item in value]
    if isinstance(value, str):
        return redact_build_output(value, env)
    return value


def _verification_for(record: ExperimentRecord) -> str:
    if record.status == "rolled_back" or record.outcome == "rolled_back":
        return "rolled_back"
    if record.outcome in {"build_failed", "failed", "timed_out", "critical_error"}:
        return "failed"
    if record.outcome in {"blocked", "approval_required"}:
        return "blocked"
    if record.outcome == "build_succeeded":
        return "build_succeeded_terrain_unverified"
    if record.outcome == "applied":
        return "applied_terrain_unverified"
    return "unverified"


class MobileService:
    """Expose existing services without duplicating their business logic."""

    def __init__(
        self,
        settings: Settings,
        *,
        project_root: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        repository: ImprovementRepository | None = None,
        improvement_service: ImprovementService | None = None,
        build_service: BuildService | None = None,
        runtime_service: RuntimeService | None = None,
        vision_service: VisionService | None = None,
        store: MobileStore | None = None,
        task_manager: TaskManager | None = None,
        git_reader: Callable[[Path], GitStatus] | None = None,
    ) -> None:
        self.settings = settings
        self.env = os.environ if env is None else env
        self.project_root = Path(
            settings.mobile.project_root if project_root is None else project_root
        ).expanduser().resolve()
        self.project: ProjectInfo = inspect_project(self.project_root)
        self.repository = repository or ImprovementRepository(
            self.project.root,
            settings.improve.experiment_root,
            env=self.env,
        )
        self.improvement = improvement_service or ImprovementService(
            self.project,
            settings,
            repository=self.repository,
            env=self.env,
        )
        self.build = build_service or BuildService(
            self.project, settings, env=self.env
        )
        self.runtime = runtime_service or RuntimeService(
            self.project, settings, env=self.env
        )
        self.vision = vision_service or VisionService(settings, env=self.env)
        self.store = store or MobileStore(
            self.project.root,
            settings.mobile.state_root,
            env=self.env,
        )
        self._git_reader = git_reader
        self.tasks = task_manager or TaskManager(
            self.execute_task,
            max_queued_tasks=settings.mobile.max_queued_tasks,
            history_limit=settings.mobile.task_history_limit,
            env=self.env,
        )
        self._decision_lock = threading.RLock()

    def close(self) -> None:
        self.tasks.close()

    # ------------------------------------------------------------------ tasks

    def submit_task(self, submission: TaskSubmission) -> dict[str, Any]:
        task = self.tasks.submit(submission)
        return self._public_task(task)

    def list_tasks(self, *, limit: int | None = None) -> dict[str, Any]:
        tasks = self.tasks.list(limit=limit)
        return {
            "tasks": [self._public_task(task) for task in tasks],
            "counts": self.tasks.counts(),
        }

    def get_task(self, task_id: str) -> dict[str, Any]:
        return self._public_task(self.tasks.get(task_id))

    def execute_task(self, task: TaskRecord) -> TaskOutcome:
        if task.kind == "inspect":
            return self._inspect_task(task)
        if task.kind == "improve":
            return self._improve_task(task)
        if task.kind == "build":
            return self._build_task(task)
        return TaskOutcome(status="failed", error=f"unsupported task kind: {task.kind}")

    def _inspect_task(self, task: TaskRecord) -> TaskOutcome:
        warnings: list[str] = []
        result: dict[str, Any] = {"project": self.project_summary()}
        try:
            result["build_environment"] = self.build.inspect().to_dict()
        except McaiError as exc:
            warnings.append(f"Build inspection is unavailable: {exc}")
        try:
            result["runtime_environment"] = self.runtime.inspect().to_dict()
        except McaiError as exc:
            warnings.append(f"Runtime inspection is unavailable: {exc}")
        return TaskOutcome(
            status="completed",
            warnings=tuple(dict.fromkeys(warnings)),
            result=result,
        )

    def _improve_task(self, task: TaskRecord) -> TaskOutcome:
        run = self.improvement.run(task.goal, approve=False, research=True)
        status = {
            "approval_required": "awaiting_approval",
            "blocked": "blocked",
            "failed": "failed",
            "timed_out": "failed",
            "completed": "completed",
            "applied": "completed",
        }.get(run.status, "failed")
        warnings = tuple(dict.fromkeys((*run.warnings, *run.errors)))
        if status == "awaiting_approval":
            next_step = (
                "Review and explicitly approve the proposal before source is written."
            )
        elif status == "completed":
            next_step = (
                "Inspect the run evidence; terrain quality is unverified unless a "
                "validated runtime screenshot exists."
            )
        else:
            next_step = (
                "Inspect the run error and retry after fixing the missing dependency."
            )
        return TaskOutcome(
            status=status,
            proposal_id=run.proposal_id,
            run_id=run.run_id,
            experiment_id=run.experiment_id,
            error="; ".join(run.errors[:5]),
            warnings=warnings,
            result={"run": self._run_summary(run), "next_step": next_step},
        )

    def _build_task(self, task: TaskRecord) -> TaskOutcome:
        try:
            report = self.build.run(
                ["build"],
                timeout=self.settings.mobile.task_timeout_seconds,
                approve=True,
            )
        except McaiError as exc:
            return TaskOutcome(
                status="blocked",
                error=str(exc),
                result={"build": {"status": "blocked"}},
            )
        warnings = tuple(dict.fromkeys(report.warnings))
        error = ""
        if not report.success:
            error = (
                f"Gradle build {report.status}; BUILD SUCCESSFUL was not confirmed"
            )
        return TaskOutcome(
            status="completed" if report.success else "failed",
            build_report_id=report.run_id,
            error=error,
            warnings=warnings,
            result={"build": self._build_summary(report)},
        )

    # --------------------------------------------------------------- dashboard

    def dashboard(self) -> dict[str, Any]:
        warnings: list[str] = []
        build_status = self._latest_build_status(warnings)
        runtime_status = self._latest_runtime_status(warnings)
        latest_run = self._latest_run_summary(warnings)
        experiments = self.list_experiments(limit=5, warnings=warnings)
        task_records = self.tasks.list(limit=self.settings.mobile.task_history_limit)
        task_dicts = [self._public_task(task) for task in task_records]
        active = [self._public_task(task) for task in self.tasks.active()]
        recent_operations = self._recent_operations(task_records, experiments)
        errors = list(self.project.warnings)
        errors.extend(warnings)
        if latest_run:
            errors.extend(latest_run.get("errors", []))
        if build_status.get("error"):
            errors.append(build_status["error"])
        if runtime_status.get("error"):
            errors.append(runtime_status["error"])
        payload = {
            "generated_at": now_iso(),
            "project": self.project_summary(),
            "repository": self.git_status().to_dict(),
            "task": {
                "active": active,
                "recent": task_dicts,
                "counts": self.tasks.counts(),
            },
            "recent_operations": recent_operations,
            "latest_run": latest_run,
            "build": build_status,
            "runtime": runtime_status,
            "experiments": experiments,
            "test_status": {
                "status": "not_run",
                "detail": (
                    "No test runner is connected to the mobile API. "
                    "Run pytest or CI outside the server."
                ),
            },
            "errors": list(dict.fromkeys(errors)),
            "limitations": self.limitations(),
        }
        return _redact_value(payload, self.env)

    def project_summary(self) -> dict[str, Any]:
        return _redact_value(
            {
                "name": self.project.name,
                "root": str(self.project.root),
                "loader": self.project.loader.value,
                "minecraft_version": self.project.minecraft_version,
                "loader_version": self.project.loader_version,
                "java_count": self.project.java_count,
                "source_roots": list(self.project.source_roots),
                "warnings": list(self.project.warnings),
            },
            self.env,
        )

    def git_status(self) -> GitStatus:
        if self._git_reader is not None:
            return self._git_reader(self.project.root)
        if not (self.project.root / ".git").exists():
            return GitStatus(available=False, error="project is not a git repository")
        git = shutil.which("git")
        if not git:
            return GitStatus(available=False, error="git is not installed")
        env = {
            key: self.env[key]
            for key in ("PATH", "HOME", "LANG", "LC_ALL")
            if key in self.env
        }
        try:
            branch = self._git_command(git, "rev-parse", "--abbrev-ref", "HEAD", env=env)
            commit = self._git_command(git, "rev-parse", "HEAD", env=env)
            dirty_text = self._git_command(
                git, "status", "--porcelain", env=env
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return GitStatus(available=False, error=f"git inspection failed: {exc}")
        if not branch or not commit:
            return GitStatus(available=False, error="git metadata is unavailable")
        return GitStatus(
            available=True,
            branch=branch.strip(),
            commit=commit.strip(),
            dirty=bool(dirty_text.strip()),
        )

    def _git_command(
        self, git: str, *args: str, env: Mapping[str, str]
    ) -> str:
        result = subprocess.run(
            [git, "-C", str(self.project.root), *args],
            capture_output=True,
            text=True,
            timeout=5,
            env=dict(env),
            check=False,
        )
        if result.returncode != 0:
            raise subprocess.SubprocessError(
                redact_build_output(result.stderr.strip(), self.env)[:300]
            )
        return result.stdout[:20_000]

    def limitations(self) -> list[str]:
        return [
            "The mobile API runs the local Python services; it does not provide a shell, "
            "arbitrary filesystem browser, or Python execution endpoint.",
            "The task queue is in-memory. All task records are lost when the server "
            "restarts; Phase 7 experiments and build/runtime evidence persist.",
            "Tasks cannot be cancelled from the mobile interface yet. A running task "
            "continues until it finishes or its underlying service times out.",
            "Minecraft launch and stop controls remain CLI-only and require explicit "
            "approval. The mobile interface monitors existing runtime evidence.",
            "No HTTPS listener is built in. Use loopback or a trusted reverse proxy; "
            "secure_cookie alone does not add TLS.",
            "Screenshots are shown only when Phase 4 runtime evidence validates a real "
            "PNG/JPEG file. No example or placeholder images are substituted.",
            "A build success is reported only when Gradle prints BUILD SUCCESSFUL. "
            "Terrain quality remains unverified unless real runtime screenshots exist.",
            "No live LLM, Gradle, Minecraft, or vision provider is exercised by the "
            "default test suite; external dependencies are required for those paths.",
        ]

    # --------------------------------------------------------------- proposals

    def list_proposals(self, *, limit: int = _MAX_LISTED_PROPOSALS) -> dict[str, Any]:
        decisions, decision_warning = self._decisions()
        proposals: list[dict[str, Any]] = []
        warnings: list[str] = []
        if decision_warning:
            warnings.append(decision_warning)
        for proposal_id in self._proposal_ids()[: max(1, min(limit, 200))]:
            try:
                proposal = self.repository.load_proposal(proposal_id)
            except McaiError as exc:
                warnings.append(f"Proposal {proposal_id} is unavailable: {exc}")
                continue
            decision = decisions.get(proposal_id)
            proposals.append(
                {
                    "proposal_id": proposal.proposal_id,
                    "plan_id": proposal.plan_id,
                    "created_at": proposal.created_at,
                    "summary": proposal.summary,
                    "reviewed": proposal.reviewed,
                    "changed_files": [
                        change.path for change in proposal.changes
                    ],
                    "warnings": list(proposal.review_warnings),
                    "decision": decision.to_dict() if decision else None,
                }
            )
        return _redact_value(
            {"proposals": proposals, "warnings": warnings}, self.env
        )

    def get_proposal(self, proposal_id: str) -> dict[str, Any]:
        self._validate_id(proposal_id, "proposal")
        proposal = self.repository.load_proposal(proposal_id)
        plan = None
        try:
            plan = self.repository.load_plan(proposal.plan_id)
        except McaiError:
            pass
        decisions, warning = self._decisions()
        decision = decisions.get(proposal.proposal_id)
        payload: dict[str, Any] = {
            "proposal": proposal.to_dict(),
            "plan": self._plan_summary(plan) if plan else None,
            "decision": decision.to_dict() if decision else None,
            "warnings": [warning] if warning else [],
        }
        return _redact_value(payload, self.env)

    def approve_proposal(
        self, proposal_id: str, *, note: str = ""
    ) -> dict[str, Any]:
        self._validate_id(proposal_id, "proposal")
        with self._decision_lock:
            decisions, warning = self._decisions()
            if warning:
                raise ConflictError(
                    f"cannot verify prior proposal decisions: {warning}",
                    code="decision_store_unreadable",
                )
            if proposal_id in decisions:
                raise ConflictError("this proposal already has an operator decision")
            proposal = self.repository.load_proposal(proposal_id)
            if not proposal.reviewed:
                raise ConflictError(
                    "proposal has not been reviewed; run Phase 7 review before approval"
                )
            reviewed, edits, experiment = self.improvement.apply(
                proposal, approve=True
            )
            decision = DecisionRecord(
                proposal_id=proposal_id,
                decision="approved",
                decided_at=now_iso(),
                note=note,
                experiment_id=experiment.experiment_id,
            )
            try:
                self.store.save_decision(decision)
            except MobileError as exc:
                raise ConflictError(
                    "source changes were applied, but the mobile decision record could "
                    f"not be saved: {exc}",
                    code="decision_record_failed",
                ) from exc
            return _redact_value(
                {
                    "proposal": reviewed.to_dict(),
                    "edits": [item.to_dict() for item in edits],
                    "experiment": experiment.to_dict(),
                    "decision": decision.to_dict(),
                },
                self.env,
            )

    def reject_proposal(self, proposal_id: str, *, note: str = "") -> dict[str, Any]:
        self._validate_id(proposal_id, "proposal")
        with self._decision_lock:
            decisions, warning = self._decisions()
            if warning:
                raise ConflictError(
                    f"cannot verify prior proposal decisions: {warning}",
                    code="decision_store_unreadable",
                )
            if proposal_id in decisions:
                raise ConflictError("this proposal already has an operator decision")
            self.repository.load_proposal(proposal_id)
            decision = DecisionRecord(
                proposal_id=proposal_id,
                decision="rejected",
                decided_at=now_iso(),
                note=note,
            )
            self.store.save_decision(decision)
            return {"decision": _redact_value(decision.to_dict(), self.env)}

    def _proposal_ids(self) -> list[str]:
        root = self.repository.proposals_root
        if not root.is_dir():
            return []
        directories = sorted(
            (item for item in root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        return [
            item.name
            for item in directories
            if _ID_RE.fullmatch(item.name) and (item / "proposal.json").is_file()
        ]

    def _plan_summary(self, plan: ImprovementPlan) -> dict[str, Any]:
        return {
            "plan_id": plan.plan_id,
            "created_at": plan.created_at,
            "goal": plan.goal,
            "status": plan.status,
            "affected_files": list(plan.affected_files),
            "risks": list(plan.risks),
            "verification_requirements": list(plan.verification_requirements),
            "warnings": list(plan.warnings),
        }

    # ------------------------------------------------------------------ builds

    def build_status(self) -> dict[str, Any]:
        warnings: list[str] = []
        return self._latest_build_status(warnings)

    def _latest_build_status(self, warnings: list[str]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": "not_run",
            "report": None,
            "environment": None,
            "error": "",
        }
        try:
            payload["environment"] = self.build.inspect().to_dict()
        except McaiError as exc:
            warnings.append(f"Build environment is unavailable: {exc}")
        try:
            report = self.build.latest_report()
        except BuildError as exc:
            if "no build reports" not in str(exc).lower():
                payload["status"] = "unavailable"
                payload["error"] = str(exc)
            return _redact_value(payload, self.env)
        payload["status"] = report.status
        payload["report"] = self._build_summary(report)
        return _redact_value(payload, self.env)

    def list_build_reports(self, *, limit: int = 20) -> dict[str, Any]:
        root = self.build.runs_root
        reports: list[dict[str, Any]] = []
        warnings: list[str] = []
        if not root.is_dir():
            return {"reports": [], "warnings": []}
        directories = sorted(
            (item for item in root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for directory in directories[: max(1, min(limit, 100))]:
            try:
                report = self.build.load_report(directory.name)
            except McaiError as exc:
                warnings.append(f"Build report {directory.name} is unavailable: {exc}")
                continue
            reports.append(self._build_summary(report))
        return _redact_value({"reports": reports, "warnings": warnings}, self.env)

    def get_build_report(self, report_id: str) -> dict[str, Any]:
        self._validate_id(report_id, "build report")
        report = self.build.load_report(report_id)
        payload = {
            "report": self._build_summary(report),
            "logs": {
                "stdout_tail": self._read_build_log(report.stdout_path),
                "stderr_tail": self._read_build_log(report.stderr_path),
            },
        }
        return _redact_value(payload, self.env)

    def _build_summary(self, report: BuildReport) -> dict[str, Any]:
        return {
            "run_id": report.run_id,
            "created_at": report.created_at,
            "project_name": report.project_name,
            "loader": report.loader,
            "minecraft_version": report.minecraft_version,
            "loader_version": report.loader_version,
            "tasks": list(report.tasks),
            "status": report.status,
            "success": report.success,
            "gradle_confirmed": report.gradle_confirmed,
            "returncode": report.returncode,
            "duration_seconds": report.duration_seconds,
            "timed_out": report.timed_out,
            "stdout_truncated": report.stdout_truncated,
            "stderr_truncated": report.stderr_truncated,
            "diagnostics": [item.to_dict() for item in report.diagnostics],
            "warnings": list(report.warnings),
            "report_path": report.report_path,
            "stdout_path": report.stdout_path,
            "stderr_path": report.stderr_path,
        }

    def _read_build_log(self, relative: str) -> str:
        if not relative:
            return ""
        try:
            path = (self.project.root / relative).resolve()
            if not path.is_relative_to(self.build.runs_root.resolve()):
                return ""
            if not path.is_file() or path.stat().st_size > _MAX_REPORT_LOG_BYTES:
                return ""
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return redact_build_output(text[-_MAX_REPORT_LOG_CHARS:], self.env)

    # ----------------------------------------------------------------- runtime

    def runtime_status(self) -> dict[str, Any]:
        warnings: list[str] = []
        return self._latest_runtime_status(warnings)

    def _latest_runtime_status(self, warnings: list[str]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": "not_run",
            "run": None,
            "environment": None,
            "error": "",
            "evidence_scope": "not_run",
        }
        try:
            payload["environment"] = self.runtime.inspect().to_dict()
        except McaiError as exc:
            warnings.append(f"Runtime environment is unavailable: {exc}")
        try:
            run = self.runtime.load_run()
        except RuntimeFailure as exc:
            if "no runtime runs" not in str(exc).lower():
                payload["status"] = "unavailable"
                payload["error"] = str(exc)
            return _redact_value(payload, self.env)
        payload["status"] = run.state
        payload["run"] = self._runtime_summary(run)
        payload["evidence_scope"] = "runtime_run_present"
        return _redact_value(payload, self.env)

    def list_runtime_runs(self, *, limit: int = _MAX_LISTED_RUNS) -> dict[str, Any]:
        root = self.runtime.runs_root
        runs: list[dict[str, Any]] = []
        warnings: list[str] = []
        if not root.is_dir():
            return {"runs": [], "warnings": []}
        directories = sorted(
            (item for item in root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for directory in directories[: max(1, min(limit, 100))]:
            if not (directory / "run.json").is_file():
                continue
            try:
                run = self.runtime.load_run(directory.name)
            except McaiError as exc:
                warnings.append(f"Runtime run {directory.name} is unavailable: {exc}")
                continue
            runs.append(self._runtime_summary(run))
        return _redact_value({"runs": runs, "warnings": warnings}, self.env)

    def get_runtime_run(self, run_id: str) -> dict[str, Any]:
        self._validate_id(run_id, "runtime run")
        run = self.runtime.load_run(run_id)
        payload: dict[str, Any] = {
            "run": self._runtime_summary(run),
            "evidence": None,
            "vision": None,
            "warnings": [],
        }
        try:
            evidence = collect_evidence(run, Path(run.runtime_dir))
            payload["evidence"] = evidence.to_dict()
        except McaiError as exc:
            payload["warnings"].append(f"Runtime evidence is unavailable: {exc}")
        vision, warning = self._vision_for_run(run)
        payload["vision"] = vision
        if warning:
            payload["warnings"].append(warning)
        return _redact_value(payload, self.env)

    def _runtime_summary(self, run: RuntimeRun) -> dict[str, Any]:
        return {
            "run_id": run.run_id,
            "state": run.state,
            "side": run.side,
            "backend": run.backend,
            "loader": run.loader,
            "minecraft_version": run.minecraft_version,
            "loader_version": run.loader_version,
            "created_at": run.created_at,
            "updated_at": run.updated_at,
            "launched_at": run.launched_at,
            "stopped_at": run.stopped_at,
            "launch_recorded": bool(run.launched_at),
            "capture_status": run.capture_status,
            "screenshots": [item.to_dict() for item in run.screenshots],
            "vision_report_path": run.vision_report_path,
            "warnings": list(run.warnings),
            "errors": list(run.errors),
        }

    # -------------------------------------------------------------- screenshots

    def list_screenshots(self, *, limit: int = 100) -> dict[str, Any]:
        items: list[ScreenshotItem] = []
        warnings: list[str] = []
        for run in self._runtime_runs():
            try:
                screenshots = runtime_screenshots_from_dir(run.runtime_dir)
            except (McaiError, VisionError) as exc:
                warnings.append(f"Runtime {run.run_id} screenshots are unavailable: {exc}")
                continue
            for index, shot in enumerate(screenshots):
                try:
                    items.append(self._screenshot_item(run, index, shot))
                except VisionError as exc:
                    warnings.append(
                        f"Runtime {run.run_id} screenshot {index} is invalid: {exc}"
                    )
        items.sort(key=lambda item: item.captured_at, reverse=True)
        return _redact_value(
            {
                "screenshots": [item.to_dict() for item in items[: max(1, min(limit, 200))]],
                "warnings": warnings,
            },
            self.env,
        )

    def get_screenshot(self, screenshot_id: str) -> dict[str, Any]:
        item, run, _path = self._screenshot_file(screenshot_id)
        vision, warning = self._vision_for_run(run)
        experiments: list[str] = []
        try:
            experiments = [
                record.experiment_id
                for record in self.repository.list_experiments(100)
                if record.runtime_results.get("runtime_run_id") == run.run_id
            ]
        except McaiError:
            pass
        payload = {
            "screenshot": item.to_dict(),
            "runtime": self._runtime_summary(run),
            "experiments": experiments,
            "vision": vision,
            "warnings": [warning] if warning else [],
        }
        return _redact_value(payload, self.env)

    def read_screenshot(self, screenshot_id: str) -> tuple[bytes, str]:
        _item, _run, path = self._screenshot_file(screenshot_id)
        try:
            if path.stat().st_size > _MAX_SCREENSHOT_BYTES:
                raise NotFoundError("screenshot is too large to serve")
            data = path.read_bytes()
        except OSError as exc:
            raise NotFoundError(f"screenshot is unavailable: {exc}") from exc
        content_type = mimetypes.guess_type(path.name)[0] or ""
        if content_type not in {"image/png", "image/jpeg"}:
            raise NotFoundError("screenshot is not a supported PNG or JPEG image")
        return data, content_type

    def _screenshot_file(self, screenshot_id: str) -> tuple[ScreenshotItem, RuntimeRun, Path]:
        if ":" not in screenshot_id:
            raise NotFoundError("screenshot not found")
        run_id, raw_index = screenshot_id.rsplit(":", 1)
        self._validate_id(run_id, "runtime run")
        try:
            index = int(raw_index)
        except ValueError as exc:
            raise NotFoundError("screenshot not found") from exc
        if index < 0:
            raise NotFoundError("screenshot not found")
        run = self.runtime.load_run(run_id)
        try:
            screenshots = runtime_screenshots_from_dir(run.runtime_dir)
        except (McaiError, VisionError) as exc:
            raise NotFoundError(f"screenshot not found: {exc}") from exc
        if index >= len(screenshots):
            raise NotFoundError("screenshot not found")
        shot = screenshots[index]
        try:
            item = self._screenshot_item(run, index, shot)
        except VisionError as exc:
            raise NotFoundError(f"screenshot not found: {exc}") from exc
        return item, run, Path(shot.path)

    def _screenshot_item(
        self, run: RuntimeRun, index: int, shot: RuntimeScreenshot
    ) -> ScreenshotItem:
        evidence = shot.evidence
        loaded = load_image(
            shot.path,
            self.settings.vision,
            source="runtime",
            runtime_run_id=run.run_id,
            display_path=evidence.path,
        )
        record = next(
            (item for item in run.screenshots if item.path == evidence.path),
            None,
        )
        return ScreenshotItem(
            screenshot_id=f"{run.run_id}:{index}",
            run_id=run.run_id,
            path=evidence.path,
            captured_at=record.captured_at if record else "",
            source=record.source if record else "runtime_evidence",
            sha256=loaded.info.sha256,
            width=loaded.info.width,
            height=loaded.info.height,
            size_bytes=loaded.info.size_bytes,
            side=run.side,
            loader=run.loader,
            minecraft_version=run.minecraft_version,
            loader_version=run.loader_version,
            vision_report_path=run.vision_report_path,
        )

    def _runtime_runs(self) -> list[RuntimeRun]:
        root = self.runtime.runs_root
        if not root.is_dir():
            return []
        runs: list[RuntimeRun] = []
        directories = sorted(
            (item for item in root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for directory in directories[:_MAX_LISTED_RUNS]:
            if not (directory / "run.json").is_file():
                continue
            try:
                runs.append(self.runtime.load_run(directory.name))
            except McaiError:
                continue
        return runs

    # ----------------------------------------------------------------- vision

    def _vision_for_run(self, run: RuntimeRun) -> tuple[dict[str, Any] | None, str]:
        runtime_dir = Path(run.runtime_dir).resolve()
        candidates: list[Path] = []
        if run.vision_report_path:
            candidates.append(runtime_dir / run.vision_report_path)
        candidates.append(runtime_dir / "vision-report.json")
        for candidate in candidates:
            try:
                path = candidate.resolve()
            except OSError:
                continue
            if not path.is_relative_to(runtime_dir) or not path.is_file():
                continue
            try:
                if path.stat().st_size > 5_000_000:
                    return None, "Vision report is too large to display"
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    return None, "Vision report is not a JSON object"
                report = VisionReport.from_dict(data)
                return report.to_dict(), ""
            except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
                return None, f"Vision report is unavailable: {exc}"
        return None, ""

    # ------------------------------------------------------------ experiments

    def list_experiments(
        self, *, limit: int = 20, warnings: list[str] | None = None
    ) -> list[dict[str, Any]]:
        try:
            records = self.repository.list_experiments(max(1, min(limit, 200)))
        except McaiError as exc:
            if warnings is not None:
                warnings.append(f"Experiment history is unavailable: {exc}")
            return []
        return [self._experiment_public(record) for record in records]

    def get_experiment(self, experiment_id: str) -> dict[str, Any]:
        self._validate_id(experiment_id, "experiment")
        record = self.repository.load_experiment(experiment_id)
        return _redact_value(self._experiment_public(record), self.env)

    def _experiment_public(self, record: ExperimentRecord) -> dict[str, Any]:
        payload = record.to_dict()
        payload["verification"] = _verification_for(record)
        payload["screenshot_evaluation"] = record.runtime_results.get(
            "visual_evaluation"
        )
        return _redact_value(payload, self.env)

    # ------------------------------------------------------------------ helpers

    def _latest_run_summary(self, warnings: list[str]) -> dict[str, Any] | None:
        try:
            run_id = self.repository.latest_run_id()
        except McaiError as exc:
            warnings.append(f"Improvement run history is unavailable: {exc}")
            return None
        if run_id is None:
            return None
        try:
            run = self.repository.load_run(run_id)
        except McaiError as exc:
            warnings.append(f"Improvement run {run_id} is unavailable: {exc}")
            return None
        return self._run_summary(run)

    def _run_summary(self, run: ImprovementRun) -> dict[str, Any]:
        return {
            "run_id": run.run_id,
            "goal": run.goal,
            "status": run.status,
            "outcome": run.outcome,
            "phase": run.phase,
            "plan_id": run.plan_id,
            "proposal_id": run.proposal_id,
            "experiment_id": run.experiment_id,
            "iterations": run.iterations,
            "max_iterations": run.max_iterations,
            "approval_required": run.approval_required,
            "created_at": run.created_at,
            "updated_at": run.updated_at,
            "finished_at": run.finished_at,
            "errors": list(run.errors),
            "warnings": list(run.warnings),
            "visual_evaluation": run.visual_evaluation,
        }

    def _decisions(self) -> tuple[dict[str, DecisionRecord], str]:
        try:
            return self.store.load_decisions(), ""
        except MobileError as exc:
            return {}, f"Proposal decisions are unavailable: {exc}"

    def _public_task(self, task: TaskRecord) -> dict[str, Any]:
        return _redact_value(task.to_dict(), self.env)

    def _recent_operations(
        self,
        tasks: Sequence[TaskRecord],
        experiments: Sequence[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        operations: list[dict[str, Any]] = []
        for task in tasks[:10]:
            operations.append(
                {
                    "type": "task",
                    "id": task.task_id,
                    "label": f"{task.kind}: {task.goal}",
                    "status": task.status,
                    "created_at": task.created_at,
                }
            )
        for experiment in experiments[:10]:
            operations.append(
                {
                    "type": "experiment",
                    "id": experiment.get("experiment_id", ""),
                    "label": experiment.get("goal", ""),
                    "status": experiment.get("verification", ""),
                    "created_at": experiment.get("updated_at", ""),
                }
            )
        operations.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return _redact_value(operations[:10], self.env)

    def _validate_id(self, value: str, kind: str) -> str:
        if not isinstance(value, str) or not _ID_RE.fullmatch(value):
            raise NotFoundError(f"{kind} not found")
        return value
