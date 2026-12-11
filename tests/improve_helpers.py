"""Shared helpers for Phase 7 improvement tests."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from mcai.build.models import BuildDiagnostic, BuildReport
from mcai.config import Settings
from mcai.improve.models import ImprovementPlan
from mcai.project.detection import inspect_project

FIXTURES = Path(__file__).parent / "fixtures"


def copy_project(tmp_path: Path, fixture: str = "forge_1_20_1") -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURES / fixture, target)
    return target


def make_report(
    *,
    success: bool,
    run_id: str = "build-1",
    diagnostics: tuple[BuildDiagnostic, ...] = (),
) -> BuildReport:
    return BuildReport(
        run_id=run_id,
        created_at="2026-12-11T00:00:00Z",
        project_root="/project",
        project_name="project",
        loader="forge",
        minecraft_version="1.20.1",
        loader_version="47.2.0",
        tasks=("build",),
        command=("gradlew", "--no-daemon", "build"),
        returncode=0 if success else 1,
        duration_seconds=1.0,
        timed_out=False,
        stdout_truncated=False,
        stderr_truncated=False,
        gradle_confirmed=success,
        success=success,
        diagnostics=diagnostics,
    )


class FakeLLM:
    name = "fake"
    model = "fake-code-1"

    def __init__(self, responses: list[str | dict[str, Any]]):
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def complete(self, messages, *, max_tokens, temperature):
        self.calls.append(
            {
                "messages": list(messages),
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        )
        if not self.responses:
            raise AssertionError("fake LLM has no remaining responses")
        response = self.responses.pop(0)
        if isinstance(response, str):
            return response
        return json.dumps(response)


class FakeBuildService:
    def __init__(self, reports: list[BuildReport] | None = None, error: Exception | None = None):
        self.reports = list(reports or [])
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def run(self, tasks, *, timeout=None):
        self.calls.append({"tasks": tuple(tasks), "timeout": timeout})
        if self.error is not None:
            raise self.error
        if not self.reports:
            raise AssertionError("fake build service has no remaining reports")
        return self.reports.pop(0)


def proposal_response(
    path: str,
    content: str,
    *,
    create: bool = False,
    summary: str = "Test proposal",
) -> dict[str, Any]:
    return {
        "summary": summary,
        "changes": [
            {
                "path": path,
                "content": content,
                "create": create,
                "rationale": "Test change.",
            }
        ],
    }


def make_service(tmp_path: Path, responses: list[str | dict[str, Any]], reports: list[BuildReport], **kwargs):
    from mcai.improve.loop import ImprovementService
    from mcai.improve.proposal import ImprovementProposalGenerator

    project_path = kwargs.pop("project_path", None) or copy_project(tmp_path)
    project = inspect_project(project_path)
    settings = kwargs.pop("settings", Settings())
    llm = FakeLLM(responses)
    generator = ImprovementProposalGenerator(settings, llm=llm)
    build = FakeBuildService(reports, kwargs.pop("build_error", None))
    service = ImprovementService(
        project,
        settings,
        generator=generator,
        build_service=build,
        **kwargs,
    )
    return project, service, llm, build


def plan_for(service, goal: str = "Make forests denser") -> ImprovementPlan:
    return service.plan(goal, research=False)
