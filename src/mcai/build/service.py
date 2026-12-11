"""Safe Gradle execution, log retention, and build reports."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from mcai.config import Settings
from mcai.errors import BuildError
from mcai.execution import CommandResult, SafeCommandRunner
from mcai.project.models import ProjectInfo

from .diagnostics import analyze_build_output
from .environment import detect_build_environment
from .models import BuildEnvironment, BuildReport
from .redaction import redact_build_output
from .tasks import build_arguments, requires_approval, validate_tasks

_MAX_REPORT_BYTES = 5_000_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class BuildService:
    """Inspect and run only allowlisted Gradle tasks inside one project root."""

    def __init__(
        self,
        project: ProjectInfo,
        settings: Settings,
        *,
        runner: SafeCommandRunner | None = None,
        env: Mapping[str, str] | None = None,
        which: Callable[[str], str | None] | None = None,
    ) -> None:
        self.project = project
        self.settings = settings
        self.root = project.root.resolve()
        self.env = os.environ if env is None else env
        self.which = which
        self.runner = runner or SafeCommandRunner.from_settings(settings)
        self.build_root = self.root / ".mcai" / "build"
        self.runs_root = self.build_root / "runs"

    def inspect(self) -> BuildEnvironment:
        return detect_build_environment(self.project, env=self.env, which=self.which)

    def setup(self) -> tuple[BuildEnvironment, Path]:
        """Create local build metadata only; never edits project configuration."""
        environment = self.inspect()
        self.build_root.mkdir(parents=True, exist_ok=True)
        path = self.build_root / "environment.json"
        payload = {
            "generated_at": _now(),
            "environment": environment.to_dict(),
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        return environment, path

    def run(
        self,
        tasks: list[str] | tuple[str, ...] | None = None,
        *,
        timeout: float | None = None,
        offline: bool = False,
        stacktrace: bool = False,
        approve: bool = False,
    ) -> BuildReport:
        selected = validate_tasks(tasks)
        if requires_approval(selected) and not approve:
            raise BuildError(
                f"tasks {', '.join(selected)} can delete build outputs; re-run with --approve"
            )
        environment = self.inspect()
        if environment.errors:
            raise BuildError("; ".join(environment.errors))
        executable = environment.gradle_executable
        if executable is None:
            raise BuildError(
                "no executable Gradle wrapper or gradle command is available; "
                "run `mcai build inspect`"
            )
        arguments = build_arguments(selected, offline=offline, stacktrace=stacktrace)
        command = (executable, *arguments)
        run_dir = self._new_run_dir()
        result = self.runner.run(command, cwd=self.root, timeout=timeout)
        report = self._report(environment, selected, command, result, run_dir)
        self._write_report(report, result, run_dir)
        return report

    def clean(
        self,
        *,
        timeout: float | None = None,
        approve: bool = False,
        offline: bool = False,
        stacktrace: bool = False,
    ) -> BuildReport:
        return self.run(
            ["clean"],
            timeout=timeout,
            offline=offline,
            stacktrace=stacktrace,
            approve=approve,
        )

    def latest_report(self) -> BuildReport:
        if not self.runs_root.is_dir():
            raise BuildError("no build reports found; run `mcai build run` first")
        directories = sorted(
            (item for item in self.runs_root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for directory in directories:
            report_path = directory / "report.json"
            if report_path.is_file():
                return self._read_report(report_path)
        raise BuildError("no build reports found; run `mcai build run` first")

    def load_report(self, path: str | Path | None = None) -> BuildReport:
        if path is None:
            return self.latest_report()
        raw = Path(path)
        base = self.runs_root.resolve()
        if raw.is_absolute():
            resolved = raw.resolve()
        else:
            direct = (self.root / raw).resolve()
            resolved = direct if direct.exists() else (base / raw).resolve()
        if not resolved.is_relative_to(base):
            raise BuildError("build report path must be inside .mcai/build/runs")
        if resolved.is_dir():
            resolved = resolved / "report.json"
        if not resolved.is_file():
            raise BuildError(f"build report not found: {path}")
        return self._read_report(resolved)

    def _report(
        self,
        environment: BuildEnvironment,
        tasks: tuple[str, ...],
        command: tuple[str, ...],
        result: CommandResult,
        run_dir: Path,
    ) -> BuildReport:
        stdout = redact_build_output(result.stdout, self.env)
        stderr = redact_build_output(result.stderr, self.env)
        combined = stdout
        if stdout and stderr:
            combined += "\n"
        combined += stderr
        diagnostics = analyze_build_output(
            combined, self.root, timed_out=result.timed_out
        )
        gradle_confirmed = (
            result.returncode == 0
            and not result.timed_out
            and "BUILD SUCCESSFUL" in combined.upper()
        )
        warnings = list(environment.warnings)
        if result.returncode == 0 and not gradle_confirmed and not result.timed_out:
            warnings.append(
                "Gradle exited 0 but did not print BUILD SUCCESSFUL; "
                "the build is not reported as successful."
            )
        if result.stdout_truncated or result.stderr_truncated:
            warnings.append(
                "Build output was truncated at the configured output limit; "
                "the saved logs may be incomplete."
            )
        relative = run_dir.relative_to(self.root).as_posix()
        return BuildReport(
            run_id=run_dir.name,
            created_at=_now(),
            project_root=str(self.root),
            project_name=environment.project_name,
            loader=environment.loader,
            minecraft_version=environment.minecraft_version,
            loader_version=environment.loader_version,
            tasks=tasks,
            command=command,
            returncode=result.returncode,
            duration_seconds=result.duration_seconds,
            timed_out=result.timed_out,
            stdout_truncated=result.stdout_truncated,
            stderr_truncated=result.stderr_truncated,
            gradle_confirmed=gradle_confirmed,
            success=gradle_confirmed,
            diagnostics=diagnostics,
            warnings=tuple(dict.fromkeys(warnings)),
            environment=environment.to_dict(),
            report_path=f"{relative}/report.json",
            stdout_path=f"{relative}/stdout.log",
            stderr_path=f"{relative}/stderr.log",
        )

    def _write_report(
        self, report: BuildReport, result: CommandResult, run_dir: Path
    ) -> None:
        stdout = redact_build_output(result.stdout, self.env)
        stderr = redact_build_output(result.stderr, self.env)
        try:
            (run_dir / "stdout.log").write_text(stdout, encoding="utf-8")
            (run_dir / "stderr.log").write_text(stderr, encoding="utf-8")
            (run_dir / "report.json").write_text(
                json.dumps(report.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            (run_dir / "report.md").write_text(report.to_markdown(), encoding="utf-8")
        except OSError as exc:
            raise BuildError(f"cannot write build report under {run_dir}: {exc}") from exc

    def _new_run_dir(self) -> Path:
        self.runs_root.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        run_dir = self.runs_root / timestamp
        counter = 1
        while run_dir.exists():
            run_dir = self.runs_root / f"{timestamp}-{counter}"
            counter += 1
        run_dir.mkdir(parents=True)
        return run_dir

    def _read_report(self, path: Path) -> BuildReport:
        try:
            if path.stat().st_size > _MAX_REPORT_BYTES:
                raise BuildError(f"build report is too large to read: {path}")
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BuildError(f"cannot read build report {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise BuildError(f"build report is not a JSON object: {path}")
        try:
            return BuildReport.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise BuildError(f"build report has invalid fields: {path}: {exc}") from exc
