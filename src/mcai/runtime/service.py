"""Prepare, launch, inspect, stop, and report isolated Minecraft runs."""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from mcai.build.redaction import redact_build_output
from mcai.config import Settings
from mcai.errors import CommandRejected, ExecutionError, RuntimeFailure
from mcai.execution import SafeCommandRunner
from mcai.project.models import ProjectInfo

from .environment import detect_runtime_environment, image_for_side
from .evidence import collect_evidence
from .isolation import (
    build_launch_command,
    build_status_command,
    build_stop_command,
    container_name,
    ensure_separate_runtime_root,
    launch_inside_command,
    validate_run_id,
)
from .models import RuntimeEnvironment, RuntimeReport, RuntimeRun, RuntimeStatus

_RUN_TIMESTAMP = "%Y%m%dT%H%M%S%fZ"
_WORLD_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_CONTAINER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{5,127}$")
_EULA_RE = re.compile(r"(?im)^\s*eula\s*=\s*true\s*$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _validate_seed(seed: str) -> str:
    seed = str(seed).strip()
    if len(seed) > 128 or any(ord(char) < 32 or ord(char) == 127 for char in seed):
        raise RuntimeFailure("world seed must be at most 128 printable characters")
    return seed


def _validate_world_name(name: str) -> str:
    if not _WORLD_NAME_RE.fullmatch(name):
        raise RuntimeFailure(
            "world name must start with a letter or digit and contain only "
            "letters, digits, dot, underscore, or hyphen"
        )
    return name


class RuntimeService:
    """Manage container-only runtime runs and retained evidence."""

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
        self.runtime = settings.runtime
        self.root = self.runtime.runtime_root.expanduser().resolve()
        self.runs_root = self.root / "runs"
        self.env = os.environ if env is None else env
        self.which = which
        self.runner = runner or SafeCommandRunner.from_settings(settings)

    def inspect(self) -> RuntimeEnvironment:
        return detect_runtime_environment(
            self.project, self.runtime, env=self.env, which=self.which
        )

    def prepare(
        self,
        *,
        side: str = "server",
        world_name: str = "mcai-test",
        seed: str = "0",
        accept_eula: bool = False,
    ) -> RuntimeRun:
        if side not in {"client", "server"}:
            raise RuntimeFailure(f"unsupported runtime side: {side}")
        world_name = _validate_world_name(world_name)
        seed = _validate_seed(seed)
        ensure_separate_runtime_root(self.root, self.project.root)
        environment = self.inspect()
        run_id = self._new_run_id()
        runtime_dir = self.runs_root / run_id
        snapshot = runtime_dir / "project"
        try:
            self.runs_root.mkdir(parents=True, exist_ok=True)
            runtime_dir.mkdir()
            self._copy_project(self.project.root, snapshot)
            for name in ("logs", "crash-reports", "screenshots", "home", "gradle"):
                (runtime_dir / name).mkdir()
            (snapshot / "run").mkdir(exist_ok=True)
            if side == "server":
                self._write_server_properties(snapshot, world_name, seed)
                if accept_eula:
                    (snapshot / "run" / "eula.txt").write_text(
                        "eula=true\n", encoding="utf-8"
                    )
            else:
                (snapshot / "run" / "screenshots").mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise RuntimeFailure(
                f"cannot prepare runtime directory {runtime_dir}: {exc}"
            ) from exc

        warnings = list(environment.warnings)
        if side == "server" and not accept_eula:
            warnings.append(
                "Minecraft EULA is not accepted in this runtime; launch will refuse "
                "until `mcai runtime prepare --accept-eula` is used."
            )
        run = RuntimeRun(
            run_id=run_id,
            project_name=self.project.name,
            project_root=str(self.project.root.resolve()),
            loader=environment.loader,
            minecraft_version=environment.minecraft_version,
            loader_version=environment.loader_version,
            side=side,
            world_name=world_name,
            seed=seed,
            image=image_for_side(environment, side),
            engine=environment.container_engine.name,
            container_name=container_name(run_id),
            runtime_dir=str(runtime_dir),
            project_snapshot="project",
            command=launch_inside_command(
                side, self.runtime.launch_timeout_seconds
            ),
            state="prepared",
            created_at=_now(),
            updated_at=_now(),
            warnings=tuple(dict.fromkeys(warnings)),
            errors=environment.errors,
        )
        self._save_run(run)
        return run

    def launch(
        self,
        run_id: str | None = None,
        *,
        approve: bool = False,
        timeout: float | None = None,
    ) -> RuntimeRun:
        if not approve:
            raise RuntimeFailure(
                "runtime launch requires explicit --approve because it starts a "
                "long-running Minecraft process"
            )
        run = self.load_run(run_id)
        if run.state in {"starting", "container_started", "running"}:
            raise RuntimeFailure(f"runtime run is already active: {run.state}")
        environment = self.inspect()
        if environment.errors:
            raise RuntimeFailure("; ".join(environment.errors))
        image = image_for_side(environment, run.side)
        if not image:
            raise RuntimeFailure(f"no container image configured for runtime.{run.side}")
        if run.side == "server":
            eula = Path(run.runtime_dir) / run.project_snapshot / "run" / "eula.txt"
            try:
                accepted = _EULA_RE.search(eula.read_text(encoding="utf-8"))
            except OSError:
                accepted = None
            if not accepted:
                raise RuntimeFailure(
                    "Minecraft EULA is not accepted in this runtime; re-run "
                    "`mcai runtime prepare --side server --accept-eula`"
                )
        command = build_launch_command(
            environment.container_engine, image, run, self.runtime
        )
        result = self.runner.run(
            command,
            cwd=run.runtime_dir,
            timeout=timeout if timeout is not None else 60.0,
        )
        if result.timed_out:
            self._fail(run, "container launch timed out before returning an id")
            raise RuntimeFailure("container launch timed out before returning an id")
        if result.returncode != 0:
            message = redact_build_output(result.stderr or result.stdout, self.env)
            self._fail(run, message.strip() or "container launch failed")
            raise RuntimeFailure(
                f"container launch failed with exit code {result.returncode}: "
                f"{message.strip() or 'no output'}"
            )
        container_id = next(
            (line.strip() for line in result.stdout.splitlines() if line.strip()), ""
        )
        if not _CONTAINER_ID_RE.fullmatch(container_id):
            self._fail(run, "container engine did not return a valid container id")
            raise RuntimeFailure("container engine did not return a valid container id")
        updated = replace(
            run,
            state="container_started",
            container_id=container_id,
            image=image,
            engine=environment.container_engine.name,
            command=command,
            launched_at=_now(),
            updated_at=_now(),
            errors=(),
        )
        self._save_run(updated)
        return updated

    def status(self, run_id: str | None = None) -> RuntimeStatus:
        run = self.load_run(run_id)
        if not run.container_id:
            return RuntimeStatus(
                run_id=run.run_id,
                state=run.state,
                engine=run.engine,
                container_id=None,
                container_started=False,
                container_running=False,
                message="runtime has not been launched",
            )
        engine = detect_runtime_environment(
            self.project, self.runtime, env=self.env, which=self.which
        ).container_engine
        if not engine.available:
            return RuntimeStatus(
                run_id=run.run_id,
                state="unknown",
                engine=engine.name,
                container_id=run.container_id,
                container_started=True,
                container_running=False,
                message=engine.reason,
            )
        command = build_status_command(engine, run.container_id)
        try:
            result = self.runner.run(command, cwd=run.runtime_dir, timeout=10.0)
        except (CommandRejected, ExecutionError) as exc:
            return RuntimeStatus(
                run_id=run.run_id,
                state="unknown",
                engine=engine.name,
                container_id=run.container_id,
                container_started=True,
                container_running=False,
                message=str(exc),
            )
        if result.timed_out or result.returncode != 0:
            message = redact_build_output(result.stderr or result.stdout, self.env)
            return RuntimeStatus(
                run_id=run.run_id,
                state="unknown",
                engine=engine.name,
                container_id=run.container_id,
                container_started=True,
                container_running=False,
                message=message.strip() or "container inspect failed",
            )
        try:
            state_data = json.loads(result.stdout.strip())
        except json.JSONDecodeError:
            return RuntimeStatus(
                run_id=run.run_id,
                state="unknown",
                engine=engine.name,
                container_id=run.container_id,
                container_started=True,
                container_running=False,
                message="container inspect returned invalid JSON",
            )
        if not isinstance(state_data, dict):
            state_data = {}
        running = bool(state_data.get("Running", False))
        status_text = str(state_data.get("Status", "")).lower()
        if running:
            state = "running"
        elif status_text in {"exited", "stopped"}:
            state = "exited"
        elif status_text:
            state = status_text
        else:
            state = "unknown"
        exit_code = state_data.get("ExitCode")
        status = RuntimeStatus(
            run_id=run.run_id,
            state=state,
            engine=engine.name,
            container_id=run.container_id,
            container_started=True,
            container_running=running,
            exit_code=int(exit_code) if isinstance(exit_code, int) else None,
            started_at=state_data.get("StartedAt") or None,
            finished_at=state_data.get("FinishedAt") or None,
            oom_killed=bool(state_data.get("OOMKilled", False)),
            message=str(state_data.get("Error", "") or ""),
        )
        self._save_run(replace(run, state=state, updated_at=_now(), errors=()))
        return status

    def stop(
        self,
        run_id: str | None = None,
        *,
        timeout: float | None = None,
    ) -> RuntimeStatus:
        run = self.load_run(run_id)
        if not run.container_id:
            raise RuntimeFailure("runtime has no container to stop")
        engine = detect_runtime_environment(
            self.project, self.runtime, env=self.env, which=self.which
        ).container_engine
        if not engine.available:
            raise RuntimeFailure(engine.reason)
        command = build_stop_command(
            engine, run.container_id, self.runtime.shutdown_grace_seconds
        )
        result = self.runner.run(
            command,
            cwd=run.runtime_dir,
            timeout=(
                timeout
                if timeout is not None
                else self.runtime.shutdown_grace_seconds + 10
            ),
        )
        if result.timed_out:
            raise RuntimeFailure("container stop timed out")
        if result.returncode != 0:
            message = redact_build_output(result.stderr or result.stdout, self.env)
            raise RuntimeFailure(
                f"container stop failed with exit code {result.returncode}: "
                f"{message.strip() or 'no output'}"
            )
        stopped = replace(
            run,
            state="stopped",
            stopped_at=_now(),
            updated_at=_now(),
            errors=(),
        )
        self._save_run(stopped)
        return RuntimeStatus(
            run_id=run.run_id,
            state="stopped",
            engine=engine.name,
            container_id=run.container_id,
            container_started=True,
            container_running=False,
            message="container stop request completed",
        )

    def report(self, run_id: str | None = None) -> RuntimeReport:
        run = self.load_run(run_id)
        runtime_dir = Path(run.runtime_dir)
        evidence = collect_evidence(
            run, runtime_dir, screenshots=self.runtime.screenshots
        )
        report = RuntimeReport(
            run_id=run.run_id,
            created_at=_now(),
            state=run.state,
            side=run.side,
            loader=run.loader,
            minecraft_version=run.minecraft_version,
            loader_version=run.loader_version,
            container_started=bool(run.container_id),
            minecraft_started=evidence.minecraft_started,
            world=evidence.world,
            loaded_mods=evidence.loaded_mods,
            logs=evidence.logs,
            crash_reports=evidence.crash_reports,
            screenshots=evidence.screenshots,
            warnings=run.warnings,
            errors=run.errors,
        )
        report_path = runtime_dir / "runtime-report.json"
        report = replace(
            report,
            report_path=report_path.relative_to(runtime_dir).as_posix(),
        )
        try:
            report_path.write_text(
                json.dumps(report.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            (runtime_dir / "runtime-report.md").write_text(
                report.to_markdown(), encoding="utf-8"
            )
        except OSError as exc:
            raise RuntimeFailure(f"cannot write runtime report: {exc}") from exc
        return report

    def load_run(self, run_id: str | None = None) -> RuntimeRun:
        if run_id is None:
            run_id = self._latest_run_id()
        validate_run_id(run_id)
        path = self.runs_root / run_id / "run.json"
        if not path.is_file():
            raise RuntimeFailure(f"runtime run not found: {run_id}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeFailure(f"cannot read runtime run {run_id}: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeFailure(f"runtime run is not a JSON object: {run_id}")
        run = RuntimeRun.from_dict(data)
        if run.run_id != run_id:
            raise RuntimeFailure(f"runtime run id mismatch: {run_id}")
        return run

    def _latest_run_id(self) -> str:
        if not self.runs_root.is_dir():
            raise RuntimeFailure(
                "no runtime runs found; run `mcai runtime prepare` first"
            )
        directories = sorted(
            (item for item in self.runs_root.iterdir() if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for directory in directories:
            if (directory / "run.json").is_file():
                return directory.name
        raise RuntimeFailure("no runtime runs found; run `mcai runtime prepare` first")

    def _new_run_id(self) -> str:
        timestamp = datetime.now(timezone.utc).strftime(_RUN_TIMESTAMP)
        candidate = timestamp
        counter = 1
        while (self.runs_root / candidate).exists():
            candidate = f"{timestamp}-{counter}"
            counter += 1
        return candidate

    def _save_run(self, run: RuntimeRun) -> None:
        path = Path(run.runtime_dir) / "run.json"
        try:
            path.write_text(
                json.dumps(run.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except OSError as exc:
            raise RuntimeFailure(f"cannot save runtime run: {exc}") from exc

    def _fail(self, run: RuntimeRun, message: str) -> None:
        self._save_run(
            replace(
                run,
                state="failed",
                updated_at=_now(),
                errors=(*run.errors, message.strip() or "runtime launch failed"),
            )
        )

    @staticmethod
    def _copy_project(source: Path, target: Path) -> None:
        ignore = shutil.ignore_patterns(
            ".git",
            ".gradle",
            ".mcai",
            "build",
            "out",
            "run",
            "runs",
            "logs",
            "crash-reports",
            "screenshots",
            "data",
        )
        shutil.copytree(source, target, ignore=ignore, symlinks=True)

    @staticmethod
    def _write_server_properties(snapshot: Path, world_name: str, seed: str) -> None:
        properties = snapshot / "run" / "server.properties"
        lines = [
            f"level-name={world_name}",
            f"level-seed={seed}",
            "online-mode=false",
            "max-players=1",
            "motd=MCAI isolated test world",
            "view-distance=6",
            "simulation-distance=4",
            "enable-command-block=false",
        ]
        properties.write_text("\n".join(lines) + "\n", encoding="utf-8")
