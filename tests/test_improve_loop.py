"""Tests for bounded improvement execution and experiment memory."""

from __future__ import annotations

import json

import pytest

from mcai.build.models import BuildDiagnostic
from mcai.config import Settings
from mcai.errors import BuildError
from mcai.improve.loop import ImprovementService
from mcai.improve.proposal import ImprovementProposalGenerator
from mcai.project.detection import inspect_project

from improve_helpers import (
    FakeBuildService,
    FakeLLM,
    copy_project,
    make_report,
    proposal_response,
)


TREE = "src/main/java/com/example/forge/worldgen/ExampleTreeFeature.java"


def _project_and_contents(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    original = (project_path / TREE).read_text(encoding="utf-8")
    initial = original.replace("return false;", "return true;")
    correction = initial.replace("return true;", "return true; // corrected")
    return project_path, project, original, initial, correction


def _service(project, responses, reports, *, settings=None, **kwargs):
    settings = settings or Settings()
    return ImprovementService(
        project,
        settings,
        generator=ImprovementProposalGenerator(settings, llm=FakeLLM(responses)),
        build_service=FakeBuildService(reports, kwargs.pop("build_error", None)),
        **kwargs,
    )


def test_run_stops_for_approval_and_does_not_build(tmp_path):
    project_path, project, original, initial, _ = _project_and_contents(tmp_path)
    build = FakeBuildService([])
    service = ImprovementService(
        project,
        Settings(),
        generator=ImprovementProposalGenerator(
            Settings(),
            llm=FakeLLM([proposal_response(TREE, initial)]),
        ),
        build_service=build,
    )

    run = service.run("Make tree feature return true", approve=False)

    assert run.status == "approval_required"
    assert run.approval_required is True
    assert run.outcome == "approval_required"
    assert run.experiment_id
    assert build.calls == []
    assert (project_path / TREE).read_text(encoding="utf-8") == original
    history = service.history()
    assert history[0].experiment_id == run.experiment_id
    assert history[0].status == "approval_required"
    assert history[0].files_changed == ()


def test_run_completes_only_after_confirmed_build(tmp_path):
    project_path, project, _, initial, _ = _project_and_contents(tmp_path)
    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [make_report(success=True)],
    )

    run = service.run("Make tree feature return true", approve=True)

    assert run.status == "completed"
    assert run.outcome == "build_succeeded"
    assert run.iterations == 1
    assert run.build_reports[0]["success"] is True
    assert "return true" in (project_path / TREE).read_text(encoding="utf-8")
    history = service.history()
    assert history[0].outcome == "build_succeeded"
    assert history[0].files_changed == (TREE,)
    assert history[0].backups
    assert run.visual_evaluation["status"] == "not_run"


def test_run_applies_build_correction_and_retries(tmp_path):
    project_path, project, _, initial, correction = _project_and_contents(tmp_path)
    diagnostic = BuildDiagnostic(
        severity="error",
        category="compile",
        message="cannot find symbol",
        file=TREE,
        line=10,
    )
    service = _service(
        project,
        [
            proposal_response(TREE, initial),
            proposal_response(TREE, correction, summary="Correction"),
        ],
        [
            make_report(success=False, diagnostics=(diagnostic,)),
            make_report(success=True, run_id="build-2"),
        ],
    )

    run = service.run(
        "Make tree feature return true",
        approve=True,
        max_iterations=2,
    )

    assert run.status == "completed"
    assert run.iterations == 2
    assert len(run.build_reports) == 2
    assert any("correction" in item for item in run.warnings) is False
    assert "corrected" in (project_path / TREE).read_text(encoding="utf-8")
    assert any("correction" in item.lower() for item in run.errors) is False


def test_run_stops_at_iteration_limit(tmp_path):
    _, project, _, initial, correction = _project_and_contents(tmp_path)
    service = _service(
        project,
        [
            proposal_response(TREE, initial),
            proposal_response(TREE, correction),
        ],
        [make_report(success=False), make_report(success=False, run_id="build-2")],
    )

    run = service.run("Improve tree generation", approve=True, max_iterations=2)

    assert run.status == "failed"
    assert run.outcome == "build_failed"
    assert run.iterations == 2
    assert len(run.build_reports) == 2
    assert service.history()[0].outcome == "build_failed"


def test_run_stops_when_build_dependency_is_unavailable(tmp_path):
    project_path, project, _, initial, _ = _project_and_contents(tmp_path)
    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [],
        build_error=BuildError("no executable Gradle wrapper"),
    )

    run = service.run("Improve tree generation", approve=True)

    assert run.status == "blocked"
    assert run.outcome == "build_unavailable"
    assert "Gradle" in " ".join(run.errors)
    assert "return true" in (project_path / TREE).read_text(encoding="utf-8")


def test_run_honors_timeout_before_build(tmp_path):
    _, project, _, initial, _ = _project_and_contents(tmp_path)
    ticks = iter([100.0, 200.0, 300.0])

    def clock():
        return next(ticks, 300.0)

    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [make_report(success=True)],
        clock=clock,
    )

    run = service.run("Improve tree generation", approve=True, timeout=10)

    assert run.status == "timed_out"
    assert run.outcome == "timed_out"
    assert run.build_reports == ()


def test_run_does_not_claim_visual_analysis_without_runtime(tmp_path):
    _, project, _, initial, _ = _project_and_contents(tmp_path)
    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [make_report(success=True)],
    )

    run = service.run("Improve tree generation", approve=True)

    assert run.visual_evaluation is not None
    assert run.visual_evaluation["status"] == "not_run"
    assert any("No runtime run" in item for item in run.visual_evaluation["limitations"])


def test_rollback_restores_experiment_backups(tmp_path):
    project_path, project, original, initial, _ = _project_and_contents(tmp_path)
    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [make_report(success=True)],
    )
    run = service.run("Improve tree generation", approve=True)
    assert "return true" in (project_path / TREE).read_text(encoding="utf-8")

    record = service.rollback(run.experiment_id, approve=True)

    assert record.status == "rolled_back"
    assert record.outcome == "rolled_back"
    assert (project_path / TREE).read_text(encoding="utf-8") == original


def test_status_loads_saved_run(tmp_path):
    _, project, _, initial, _ = _project_and_contents(tmp_path)
    service = _service(
        project,
        [proposal_response(TREE, initial)],
        [make_report(success=True)],
    )
    run = service.run("Improve tree generation", approve=True)
    loaded = service.status(run.run_id)
    assert loaded.run_id == run.run_id
    assert loaded.status == "completed"
    assert loaded.experiment_id == run.experiment_id
