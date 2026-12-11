"""Bounded autonomous improvement orchestration."""

from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mcai.build.redaction import redact_build_output
from mcai.build.research import research_build_report
from mcai.build.service import BuildService
from mcai.config import Settings
from mcai.errors import (
    BuildError,
    ImprovementError,
    ImprovementUnavailable,
    McaiError,
)
from mcai.project.editing import EditResult, ProjectEditor
from mcai.project.models import ProjectInfo

from .evaluation import VisualEvaluator
from .models import (
    ExperimentRecord,
    ImprovementPlan,
    ImprovementProposal,
    ImprovementRun,
    VisualEvaluation,
)
from .planner import ImprovementPlanner
from .proposal import (
    ImprovementProposalGenerator,
    apply_proposal,
    review_proposal,
    rollback_backups,
)
from .repository import ImprovementRepository

_MAX_PROBLEMS = 20


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class ImprovementService:
    """Coordinate planning, approval, edits, builds, visuals, and memory."""

    def __init__(
        self,
        project: ProjectInfo,
        settings: Settings,
        *,
        repository: ImprovementRepository | None = None,
        planner: ImprovementPlanner | None = None,
        generator: ImprovementProposalGenerator | None = None,
        editor: ProjectEditor | None = None,
        build_service: Any | None = None,
        visual_evaluator: VisualEvaluator | None = None,
        vision_provider: object | None = None,
        env: Mapping[str, str] | None = None,
        clock=time.monotonic,
    ) -> None:
        self.project = project
        self.settings = settings
        self.env = os.environ if env is None else env
        self.clock = clock
        self.repository = repository or ImprovementRepository(
            project.root,
            settings.improve.experiment_root,
            env=self.env,
        )
        self.editor = editor or ProjectEditor(project.root)
        self.planner = planner or ImprovementPlanner(
            project,
            settings,
            repository=self.repository,
            env=self.env,
        )
        self.generator = generator or ImprovementProposalGenerator(
            settings,
            env=self.env,
        )
        self.build_service = build_service or BuildService(project, settings)
        self.visual_evaluator = visual_evaluator or VisualEvaluator(
            project,
            settings,
            vision_provider=vision_provider,
            env=self.env,
        )

    def plan(self, goal: str, *, research: bool = True) -> ImprovementPlan:
        return self.planner.plan(goal, research=research)

    def review(
        self,
        plan_id: str,
        *,
        proposal: ImprovementProposal | None = None,
        proposal_path: str | Path | None = None,
        generate: bool = False,
    ) -> ImprovementProposal:
        plan = self.planner.hydrate(self.repository.load_plan(plan_id))
        if proposal is None and proposal_path is not None:
            proposal = self._load_proposal(proposal_path)
        if proposal is None and (generate or self.generator.available):
            proposal = self.generator.generate(plan)
        if proposal is None:
            raise ImprovementUnavailable(
                "no proposal was supplied and no LLM provider is configured; "
                "use --proposal or configure [llm]"
            )
        reviewed = review_proposal(
            plan,
            proposal,
            project=self.project,
            editor=self.editor,
            settings=self.settings,
        )
        self.repository.save_proposal(reviewed)
        return reviewed

    def apply(
        self,
        proposal: ImprovementProposal,
        *,
        approve: bool = False,
        run_id: str = "",
    ) -> tuple[ImprovementProposal, tuple[EditResult, ...], ExperimentRecord]:
        if not proposal.reviewed:
            if not proposal.plan_id:
                raise ImprovementError("proposal has no plan id and has not been reviewed")
            plan = self.repository.load_plan(proposal.plan_id)
            proposal = review_proposal(
                plan,
                proposal,
                project=self.project,
                editor=self.editor,
                settings=self.settings,
            )
        self.repository.save_proposal(proposal)
        if not approve:
            raise ImprovementError(
                "refusing to write source without explicit approval; re-run with --approve"
            )
        plan = self.repository.load_plan(proposal.plan_id)
        run = self._new_run(plan.goal, max_iterations=1, run_id=run_id)
        run = replace(
            run,
            plan_id=plan.plan_id,
            proposal_id=proposal.proposal_id,
            phase="edit",
        )
        self.repository.save_run(run)
        edits = self._apply_reviewed(proposal)
        experiment = self._persist_experiment(
            run=run,
            plan=plan,
            proposal=proposal,
            edits=edits,
            build_reports=(),
            visual=None,
            status="applied",
            outcome="applied",
            problems=(),
            successful=("Reviewed source changes were applied with backups.",),
            unsuccessful=(),
            warnings=proposal.review_warnings,
        )
        run = replace(
            run,
            status="applied",
            outcome="applied",
            phase="save",
            experiment_id=experiment.experiment_id,
            finished_at=_now(),
            updated_at=_now(),
        )
        self.repository.save_run(run)
        return proposal, edits, experiment

    def run(
        self,
        goal: str,
        *,
        approve: bool = False,
        max_iterations: int | None = None,
        timeout: float | None = None,
        runtime_run_id: str | None = None,
        references: Sequence[str | Path] = (),
        research: bool = True,
    ) -> ImprovementRun:
        selected_iterations = (
            self.settings.improve.max_iterations
            if max_iterations is None
            else max_iterations
        )
        if isinstance(selected_iterations, bool) or not isinstance(selected_iterations, int):
            raise ImprovementError("max_iterations must be an integer")
        if not 1 <= selected_iterations <= 20:
            raise ImprovementError("max_iterations must be between 1 and 20")
        selected_timeout = (
            self.settings.improve.timeout_seconds
            if timeout is None
            else timeout
        )
        if (
            isinstance(selected_timeout, bool)
            or not isinstance(selected_timeout, (int, float))
            or selected_timeout <= 0
        ):
            raise ImprovementError("timeout must be a positive number")
        deadline = self.clock() + float(selected_timeout)

        run = self._new_run(goal, max_iterations=selected_iterations)
        self.repository.save_run(run)
        plan: ImprovementPlan | None = None
        proposal: ImprovementProposal | None = None
        edits: list[EditResult] = []
        build_reports: list[dict[str, Any]] = []
        problems: list[str] = []
        warnings: list[str] = []
        successful: list[str] = []
        unsuccessful: list[str] = []

        try:
            run = replace(run, phase="understand", status="running")
            self.repository.save_run(run)
            plan = self.plan(goal, research=research)
            run = replace(run, plan_id=plan.plan_id, phase="plan")
            self.repository.save_run(run)

            run = replace(run, phase="propose")
            self.repository.save_run(run)
            try:
                proposal = self.generator.generate(plan)
            except ImprovementUnavailable as exc:
                return self._finish(
                    run,
                    plan,
                    None,
                    (),
                    (),
                    None,
                    status="blocked",
                    outcome="dependency_unavailable",
                    problems=(str(exc),),
                    warnings=tuple(warnings),
                    successful=tuple(successful),
                    unsuccessful=tuple(unsuccessful),
                )
            proposal = self._review_and_save(plan, proposal)
            run = replace(run, proposal_id=proposal.proposal_id, phase="approve")
            self.repository.save_run(run)

            if not approve:
                run = replace(
                    run,
                    status="approval_required",
                    outcome="approval_required",
                    phase="approve",
                    approval_required=True,
                    finished_at=_now(),
                    updated_at=_now(),
                )
                experiment = self._persist_experiment(
                    run=run,
                    plan=plan,
                    proposal=proposal,
                    edits=(),
                    build_reports=(),
                    visual=None,
                    status="approval_required",
                    outcome="approval_required",
                    problems=(),
                    successful=(),
                    unsuccessful=(),
                    warnings=proposal.review_warnings,
                )
                run = replace(run, experiment_id=experiment.experiment_id)
                self.repository.save_run(run)
                return run

            run = replace(run, phase="edit")
            self.repository.save_run(run)
            edits.extend(self._apply_reviewed(proposal))
            successful.append("Reviewed source changes were applied with backups.")
            run = replace(run, experiment_id=self.repository.new_id("experiment"))
            self.repository.save_run(run)

            build_succeeded = False
            for iteration in range(1, selected_iterations + 1):
                if self.clock() >= deadline:
                    return self._finish(
                        run,
                        plan,
                        proposal,
                        tuple(edits),
                        tuple(build_reports),
                        None,
                        status="timed_out",
                        outcome="timed_out",
                        problems=tuple(problems),
                        warnings=tuple(warnings),
                        successful=tuple(successful),
                        unsuccessful=tuple(unsuccessful),
                    )
                remaining = max(0.1, deadline - self.clock())
                run = replace(run, phase="build", iterations=iteration)
                self.repository.save_run(run)
                try:
                    report = self.build_service.run(
                        ["build"],
                        timeout=remaining,
                    )
                except BuildError as exc:
                    problems.append(redact_build_output(str(exc), self.env))
                    return self._finish(
                        run,
                        plan,
                        proposal,
                        tuple(edits),
                        tuple(build_reports),
                        None,
                        status="blocked",
                        outcome="build_unavailable",
                        problems=tuple(problems),
                        warnings=tuple(warnings),
                        successful=tuple(successful),
                        unsuccessful=tuple(unsuccessful),
                    )
                report_dict = self._report_dict(report)
                build_reports.append(report_dict)
                run = replace(run, build_reports=tuple(build_reports))
                self.repository.save_run(run)
                if bool(getattr(report, "success", False)):
                    build_succeeded = True
                    successful.append(
                        f"Gradle build succeeded on iteration {iteration}."
                    )
                    break
                diagnostics = self._diagnostic_problems(report)
                problems.extend(diagnostics)
                unsuccessful.append(
                    f"Build iteration {iteration} failed; diagnostics were captured."
                )
                research_data, research_warnings = self._research_build(report)
                warnings.extend(research_warnings)
                if iteration >= selected_iterations:
                    return self._finish(
                        run,
                        plan,
                        proposal,
                        tuple(edits),
                        tuple(build_reports),
                        None,
                        status="failed",
                        outcome="build_failed",
                        problems=tuple(problems[:_MAX_PROBLEMS]),
                        warnings=tuple(dict.fromkeys(warnings)),
                        successful=tuple(successful),
                        unsuccessful=tuple(unsuccessful),
                    )
                run = replace(run, phase="correct")
                self.repository.save_run(run)
                try:
                    correction = self.generator.generate(
                        plan,
                        previous_build=report,
                        previous_research=research_data,
                    )
                except ImprovementUnavailable as exc:
                    problems.append(str(exc))
                    return self._finish(
                        run,
                        plan,
                        proposal,
                        tuple(edits),
                        tuple(build_reports),
                        None,
                        status="blocked",
                        outcome="correction_unavailable",
                        problems=tuple(problems[:_MAX_PROBLEMS]),
                        warnings=tuple(dict.fromkeys(warnings)),
                        successful=tuple(successful),
                        unsuccessful=tuple(unsuccessful),
                    )
                proposal = self._review_and_save(plan, correction)
                run = replace(run, proposal_id=proposal.proposal_id)
                self.repository.save_run(run)
                edits.extend(self._apply_reviewed(proposal))
                successful.append("A build correction was reviewed and applied.")

            if not build_succeeded:
                return self._finish(
                    run,
                    plan,
                    proposal,
                    tuple(edits),
                    tuple(build_reports),
                    None,
                    status="failed",
                    outcome="build_failed",
                    problems=tuple(problems[:_MAX_PROBLEMS]),
                    warnings=tuple(dict.fromkeys(warnings)),
                    successful=tuple(successful),
                    unsuccessful=tuple(unsuccessful),
                )

            run = replace(run, phase="evaluate")
            self.repository.save_run(run)
            if self.clock() >= deadline:
                visual = VisualEvaluation(
                    status="not_run",
                    warnings=(
                        "The improvement timeout expired before visual evaluation; "
                        "no screenshot analysis was performed.",
                    ),
                    limitations=(
                        "No visual claim is made for this run.",
                    ),
                )
            else:
                visual = self.visual_evaluator.evaluate(
                    runtime_run_id,
                    references=references,
                )
            if visual.status == "analyzed":
                successful.append("Runtime screenshots were evaluated by the vision system.")
            warnings.extend(visual.warnings)
            run = replace(
                run,
                visual_evaluation=visual.to_dict(),
                phase="save",
            )
            self.repository.save_run(run)
            return self._finish(
                run,
                plan,
                proposal,
                tuple(edits),
                tuple(build_reports),
                visual,
                status="completed",
                outcome="build_succeeded",
                problems=tuple(problems[:_MAX_PROBLEMS]),
                warnings=tuple(dict.fromkeys(warnings)),
                successful=tuple(successful),
                unsuccessful=tuple(unsuccessful),
            )
        except McaiError as exc:
            status = "blocked" if isinstance(exc, ImprovementUnavailable) else "failed"
            return self._finish(
                run,
                plan,
                proposal,
                tuple(edits),
                tuple(build_reports),
                None,
                status=status,
                outcome=status,
                problems=tuple((*problems, redact_build_output(str(exc), self.env))[:_MAX_PROBLEMS]),
                warnings=tuple(dict.fromkeys(warnings)),
                successful=tuple(successful),
                unsuccessful=tuple(unsuccessful),
            )
        except Exception as exc:
            return self._finish(
                run,
                plan,
                proposal,
                tuple(edits),
                tuple(build_reports),
                None,
                status="failed",
                outcome="critical_error",
                problems=tuple(
                    (*problems, redact_build_output(str(exc), self.env))[:_MAX_PROBLEMS]
                ),
                warnings=tuple(dict.fromkeys(warnings)),
                successful=tuple(successful),
                unsuccessful=tuple(unsuccessful),
            )

    def load_proposal(self, proposal_path: str | Path) -> ImprovementProposal:
        return self._load_proposal(proposal_path)

    def status(self, run_id: str | None = None) -> ImprovementRun:
        return self.repository.load_run(run_id)

    def history(self, limit: int | None = None) -> tuple[ExperimentRecord, ...]:
        selected = self.settings.improve.history_limit if limit is None else limit
        return self.repository.list_experiments(selected)

    def rollback(
        self,
        experiment_id: str,
        *,
        approve: bool = False,
    ) -> ExperimentRecord:
        record = self.repository.load_experiment(experiment_id)
        rollback_backups(self.editor, record.backups, approve=approve)
        updated = replace(
            record,
            status="rolled_back",
            outcome="rolled_back",
            updated_at=_now(),
            warnings=(
                *record.warnings,
                "All recorded source backups were restored.",
            ),
        )
        self.repository.save_experiment(updated)
        return updated

    def _new_run(
        self,
        goal: str,
        *,
        max_iterations: int,
        run_id: str = "",
    ) -> ImprovementRun:
        now = _now()
        return ImprovementRun(
            run_id=run_id or self.repository.new_id("run"),
            created_at=now,
            updated_at=now,
            goal=" ".join(goal.split()),
            project_name=self.project.name,
            project_root=str(self.project.root),
            loader=self.project.loader.value,
            minecraft_version=self.project.minecraft_version,
            loader_version=self.project.loader_version,
            max_iterations=max_iterations,
            started_at=now,
        )

    def _review_and_save(
        self,
        plan: ImprovementPlan,
        proposal: ImprovementProposal,
    ) -> ImprovementProposal:
        reviewed = review_proposal(
            plan,
            proposal,
            project=self.project,
            editor=self.editor,
            settings=self.settings,
        )
        self.repository.save_proposal(reviewed)
        return reviewed

    def _apply_reviewed(
        self,
        proposal: ImprovementProposal,
    ) -> tuple[EditResult, ...]:
        return apply_proposal(
            proposal,
            project=self.project,
            editor=self.editor,
            approve=True,
            settings=self.settings,
        )

    def _load_proposal(self, proposal_path: str | Path) -> ImprovementProposal:
        raw = Path(proposal_path).expanduser()
        if raw.is_file():
            try:
                if raw.stat().st_size > 10_000_000:
                    raise ImprovementError(f"proposal file is too large: {raw}")
                data = json.loads(raw.read_text(encoding="utf-8"))
            except OSError as exc:
                raise ImprovementError(f"cannot read proposal {raw}: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise ImprovementError(f"proposal is invalid JSON: {raw}: {exc}") from exc
            if not isinstance(data, dict):
                raise ImprovementError(f"proposal is not a JSON object: {raw}")
            return ImprovementProposal.from_dict(data)
        return self.repository.load_proposal(str(proposal_path))

    def _report_dict(self, report: Any) -> dict[str, Any]:
        if hasattr(report, "to_dict"):
            data = report.to_dict()
            if isinstance(data, dict):
                return data
        return {"success": bool(getattr(report, "success", False))}

    def _diagnostic_problems(self, report: Any) -> list[str]:
        problems: list[str] = []
        for item in getattr(report, "diagnostics", ()) or ():
            if isinstance(item, dict):
                category = str(item.get("category", "build"))
                message = str(item.get("message", ""))
            else:
                category = str(getattr(item, "category", "build"))
                message = str(getattr(item, "message", ""))
            if message:
                problems.append(f"{category}: {message}")
        if not problems:
            problems.append("The Gradle build did not succeed; no structured diagnostic was extracted.")
        return problems

    def _research_build(self, report: Any) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
        try:
            return research_build_report(
                report,
                settings=self.settings,
                db_path=self.settings.knowledge.database_path,
                limit=self.settings.improve.research_limit,
            )
        except Exception as exc:
            return None, (f"Build research failed: {exc}",)

    def _finish(
        self,
        run: ImprovementRun,
        plan: ImprovementPlan | None,
        proposal: ImprovementProposal | None,
        edits: tuple[EditResult, ...],
        build_reports: tuple[dict[str, Any], ...],
        visual: VisualEvaluation | None,
        *,
        status: str,
        outcome: str,
        problems: tuple[str, ...],
        warnings: tuple[str, ...],
        successful: tuple[str, ...],
        unsuccessful: tuple[str, ...],
    ) -> ImprovementRun:
        experiment = self._persist_experiment(
            run=run,
            plan=plan,
            proposal=proposal,
            edits=edits,
            build_reports=build_reports,
            visual=visual,
            status=status,
            outcome=outcome,
            problems=problems,
            successful=successful,
            unsuccessful=unsuccessful,
            warnings=warnings,
        )
        updated = replace(
            run,
            status=status,
            outcome=outcome,
            phase="save",
            experiment_id=experiment.experiment_id,
            build_reports=build_reports,
            visual_evaluation=visual.to_dict() if visual else run.visual_evaluation,
            errors=tuple(problems),
            warnings=tuple(dict.fromkeys((*run.warnings, *warnings))),
            approval_required=status == "approval_required",
            finished_at=_now(),
            updated_at=_now(),
        )
        self.repository.save_run(updated)
        return updated

    def _persist_experiment(
        self,
        *,
        run: ImprovementRun,
        plan: ImprovementPlan | None,
        proposal: ImprovementProposal | None,
        edits: tuple[EditResult, ...],
        build_reports: tuple[dict[str, Any], ...],
        visual: VisualEvaluation | None,
        status: str,
        outcome: str,
        problems: tuple[str, ...],
        successful: tuple[str, ...],
        unsuccessful: tuple[str, ...],
        warnings: tuple[str, ...],
    ) -> ExperimentRecord:
        experiment_id = run.experiment_id or self.repository.new_id("experiment")
        existing: ExperimentRecord | None = None
        if run.experiment_id:
            try:
                existing = self.repository.load_experiment(run.experiment_id)
            except ImprovementError:
                existing = None
        created_at = existing.created_at if existing else _now()
        record = ExperimentRecord(
            experiment_id=experiment_id,
            created_at=created_at,
            updated_at=_now(),
            goal=plan.goal if plan is not None else run.goal,
            project_name=self.project.name,
            project_root=str(self.project.root),
            loader=self.project.loader.value,
            minecraft_version=self.project.minecraft_version,
            loader_version=self.project.loader_version,
            plan_id=plan.plan_id if plan is not None else run.plan_id,
            proposal_id=proposal.proposal_id if proposal is not None else run.proposal_id,
            run_id=run.run_id,
            status=status,
            files_changed=tuple(item.path for item in edits),
            backups=tuple(item.backup for item in edits if item.backup),
            build_results=build_reports,
            runtime_results=(
                {
                    "runtime_run_id": visual.runtime_run_id,
                    "visual_evaluation": visual.to_dict(),
                }
                if visual is not None
                else {}
            ),
            screenshot_references=(
                tuple(
                    dict.fromkeys(
                        (*visual.reference_images, *visual.screenshots)
                    )
                )
                if visual is not None
                else ()
            ),
            vision_reports=(visual.report_paths if visual is not None else ()),
            problems=problems[:_MAX_PROBLEMS],
            successful_approaches=successful,
            unsuccessful_approaches=unsuccessful,
            outcome=outcome,
            warnings=tuple(dict.fromkeys(warnings)),
        )
        self.repository.save_experiment(record)
        return record
