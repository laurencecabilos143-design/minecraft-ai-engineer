"""Prepare, launch, inspect, stop, and report isolated Minecraft runs."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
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
from .host import (
    host_launch_command,
    host_process_running,
    start_host_process,
    stop_host_process,
)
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
from .screenshots import capture_minecraft_screenshots

_RUN_TIMESTAMP = "%Y%m%dT%H%M%S%fZ"
_WORLD_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_CONTAINER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{5,127}$")
_EULA_RE = re.compile(r"(?im)^\s*eula\s*=\s*true\s*$")
_MOD_JAR_MAX_BYTES = 250_000_000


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
    """Manage container or approved host runtime runs and retained evidence."""

    def __init__(
        self,
        project: ProjectInfo,
        settings: Settings,
        *,
        runner: SafeCommandRunner | None = None,
        env: Mapping[str, str] | None = None,
        which: Callable[[str], str | None] | None = None,
        vision_provider: object | None = None,
    ) -> None:
        self.project = project
        self.settings = settings
        self.runtime = settings.runtime
        self.root = self.runtime.runtime_root.expanduser().resolve()
        self.runs_root = self.root / "runs"
        self.env = os.environ if env is None else env
        self.which = which
        self.runner = runner or SafeCommandRunner.from_settings(settings)
        self.vision_provider = vision_provider

    def inspect(self, backend: str | None = None) -> RuntimeEnvironment:
        return detect_runtime_environment(
            self.project,
            self.runtime,
            backend=backend,
            env=self.env,
            which=self.which,
        )

    def prepare(
        self,
        *,
        side: str = "server",
        world_name: str = "mcai-test",
        seed: str = "0",
        accept_eula: bool = False,
        backend: str | None = None,
        mod_jars: tuple[str | Path, ...] = (),
    ) -> RuntimeRun:
        if side not in {"client", "server"}:
            raise RuntimeFailure(f"unsupported runtime side: {side}")
        selected_backend = str(backend or self.runtime.backend).strip().lower()
        if selected_backend not in {"container", "host"}:
            raise RuntimeFailure(f"unsupported runtime backend: {selected_backend}")
        if selected_backend == "host" and not self.runtime.allow_host_execution:
            raise RuntimeFailure(
                "host execution is disabled; set runtime.allow_host_execution = true "
                "before preparing a host run"
            )
        world_name = _validate_world_name(world_name)
        seed = _validate_seed(seed)
        ensure_separate_runtime_root(self.root, self.project.root)
        environment = self.inspect(selected_backend)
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
            copied_mods = self._copy_mod_jars(snapshot, mod_jars)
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
        if selected_backend == "container" and self.runtime.capture_screenshots:
            warnings.append(
                "runtime.capture_screenshots currently requires the host backend; "
                "container screenshot capture is not implemented."
            )
        if selected_backend == "host":
            command = host_launch_command(snapshot, side, self.runtime)
        else:
            command = launch_inside_command(side, self.runtime.launch_timeout_seconds)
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
            image="" if selected_backend == "host" else image_for_side(environment, side),
            engine="host" if selected_backend == "host" else environment.container_engine.name,
            container_name=container_name(run_id),
            runtime_dir=str(runtime_dir),
            project_snapshot="project",
            command=command,
            state="prepared",
            created_at=_now(),
            updated_at=_now(),
            warnings=tuple(dict.fromkeys(warnings)),
            errors=environment.errors,
            backend=selected_backend,
            mod_jars=copied_mods,
        )
        self._save_run(run)
        return run

    def launch(
        self,
        run_id: str | None = None,
        *,
        approve: bool = False,
        timeout: float | None = None,
        capture: bool = False,
    ) -> RuntimeRun:
        if not approve:
            raise RuntimeFailure(
                "runtime launch requires explicit --approve because it starts a "
                "long-running Minecraft process"
            )
        run = self.load_run(run_id)
        if run.state in {
            "starting",
            "container_started",
            "running",
            "process_started",
        }:
            raise RuntimeFailure(f"runtime run is already active: {run.state}")
        if capture and (run.backend != "host" or run.side != "client"):
            raise RuntimeFailure(
                "screenshot capture currently requires a host-backend client run"
            )
        if capture and not self.runtime.capture_screenshots:
            raise RuntimeFailure(
                "screenshot capture is disabled; set runtime.capture_screenshots = true"
            )
        environment = self.inspect(run.backend)
        if environment.errors:
            raise RuntimeFailure("; ".join(environment.errors))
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
        if run.backend == "host":
            return self._launch_host(run, environment, capture=capture)
        image = image_for_side(environment, run.side)
        if not image:
            raise RuntimeFailure(f"no container image configured for runtime.{run.side}")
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

    def _launch_host(
        self,
        run: RuntimeRun,
        environment: RuntimeEnvironment,
        *,
        capture: bool,
    ) -> RuntimeRun:
        config = next(
            (item for item in environment.launch_configs if item.side == run.side),
            None,
        )
        if config is not None and not config.available:
            raise RuntimeFailure(config.reason)
        process = start_host_process(
            run,
            self.runtime,
            self.runner.policy,
        )
        updated = replace(
            run,
            state="process_started",
            pid=process.pid,
            process_start_ticks=process.start_ticks,
            engine="host",
            command=process.command,
            launched_at=_now(),
            updated_at=_now(),
            errors=(),
            capture_status="pending" if capture else "not_requested",
            capture_notes=(),
        )
        self._save_run(updated)
        if not capture:
            return updated
        time.sleep(self.runtime.capture_start_delay_seconds)
        try:
            return self.capture(updated.run_id)
        except Exception as exc:
            try:
                stop_host_process(
                    updated.pid,
                    updated,
                    grace_seconds=self.runtime.shutdown_grace_seconds,
                )
            except RuntimeFailure:
                pass
            current = self.load_run(updated.run_id)
            self._save_run(
                replace(
                    current,
                    state="failed",
                    updated_at=_now(),
                    capture_status="failed",
                    errors=(*current.errors, str(exc)),
                )
            )
            raise

    def _which_tool(self, name: str) -> str | None:
        if self.which is not None:
            found = self.which(name)
            if found:
                return found
        return shutil.which(name)

    def capture(
        self,
        run_id: str | None = None,
        *,
        count: int = 1,
        timeout: float | None = None,
        interval: float | None = None,
    ) -> RuntimeRun:
        if timeout is not None and timeout < 0:
            raise RuntimeFailure("screenshot timeout must be non-negative")
        if interval is not None and interval < 0:
            raise RuntimeFailure("screenshot interval must be non-negative")
        run = self.load_run(run_id)
        if run.backend != "host":
            raise RuntimeFailure("screenshot capture requires a host-backend run")
        if run.side != "client":
            raise RuntimeFailure("screenshot capture requires a client run")
        if not self.runtime.capture_screenshots:
            raise RuntimeFailure(
                "screenshot capture is disabled; set runtime.capture_screenshots = true"
            )
        if not host_process_running(run.pid, run):
            if run.pid:
                current = self.load_run(run.run_id)
                self._save_run(
                    replace(
                        current,
                        capture_status="failed",
                        capture_notes=(
                            *current.capture_notes,
                            "host Minecraft process is not running",
                        ),
                        updated_at=_now(),
                    )
                )
            raise RuntimeFailure("host Minecraft process is not running")
        try:
            records = capture_minecraft_screenshots(
                run,
                self.runtime,
                runner=self.runner,
                env=self.env,
                which=self._which_tool,
                count=count,
                timeout=timeout,
                interval=interval,
            )
        except RuntimeFailure as exc:
            current = self.load_run(run.run_id)
            self._save_run(
                replace(
                    current,
                    capture_status="failed",
                    capture_notes=(*current.capture_notes, str(exc)),
                    updated_at=_now(),
                )
            )
            raise
        seen = {item.path for item in run.screenshots}
        screenshots = (
            *run.screenshots,
            *(item for item in records if item.path not in seen),
        )
        updated = replace(
            run,
            screenshots=screenshots,
            capture_status="captured",
            capture_notes=(
                "Screenshots were captured from the focused Minecraft client window "
                "with the F2 key and validated as PNG/JPEG files.",
            ),
            updated_at=_now(),
        )
        self._save_run(updated)
        return updated

    def status(self, run_id: str | None = None) -> RuntimeStatus:
        run = self.load_run(run_id)
        if run.backend == "host":
            if not run.pid:
                return RuntimeStatus(
                    run_id=run.run_id,
                    state=run.state,
                    engine="host",
                    container_id=None,
                    container_started=False,
                    container_running=False,
                    backend="host",
                    process_started=False,
                    process_running=False,
                    message="host runtime has not been launched",
                )
            try:
                running = host_process_running(run.pid, run)
            except RuntimeFailure as exc:
                return RuntimeStatus(
                    run_id=run.run_id,
                    state="unknown",
                    engine="host",
                    container_id=None,
                    container_started=False,
                    container_running=False,
                    backend="host",
                    process_id=run.pid,
                    process_started=True,
                    process_running=False,
                    message=str(exc),
                )
            state = "running" if running else "exited"
            status = RuntimeStatus(
                run_id=run.run_id,
                state=state,
                engine="host",
                container_id=None,
                container_started=False,
                container_running=False,
                backend="host",
                process_id=run.pid,
                process_started=True,
                process_running=running,
                started_at=run.launched_at,
                message=(
                    "host Gradle/Minecraft process is running"
                    if running
                    else "host process is no longer running; exit code was not retained"
                ),
            )
            self._save_run(replace(run, state=state, updated_at=_now()))
            return status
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
            self.project,
            self.runtime,
            backend=run.backend,
            env=self.env,
            which=self.which,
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
        if run.backend == "host":
            stop_host_process(
                run.pid,
                run,
                grace_seconds=(
                    timeout
                    if timeout is not None
                    else self.runtime.shutdown_grace_seconds
                ),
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
                engine="host",
                container_id=None,
                container_started=False,
                container_running=False,
                backend="host",
                process_id=run.pid,
                process_started=bool(run.pid),
                process_running=False,
                message="host process stop request completed",
            )
        if not run.container_id:
            raise RuntimeFailure("runtime has no container to stop")
        engine = detect_runtime_environment(
            self.project,
            self.runtime,
            backend=run.backend,
            env=self.env,
            which=self.which,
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
            backend=run.backend,
            process_started=bool(run.pid),
            capture_status=run.capture_status,
            vision_report_path=run.vision_report_path,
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

    def analyze_screenshots(
        self,
        run_id: str | None = None,
        *,
        prompt: str | None = None,
        output: str | Path | None = None,
    ):
        """Pass real runtime screenshots to the Phase 5 vision service."""
        from mcai.vision.runtime import load_runtime_images, runtime_screenshots_from_dir
        from mcai.vision.service import VisionService

        run = self.load_run(run_id)
        screenshots = runtime_screenshots_from_dir(run.runtime_dir)
        images = load_runtime_images(screenshots, self.settings)
        target = (
            Path(output).expanduser()
            if output is not None
            else Path(run.runtime_dir) / "vision-report.json"
        )
        report = VisionService(
            self.settings,
            provider=self.vision_provider,
            env=self.env,
        ).analyze(
            images,
            prompt=prompt,
            output=target,
        )
        runtime_dir = Path(run.runtime_dir).resolve()
        try:
            relative = Path(report.report_path).resolve().relative_to(runtime_dir)
            report_path = relative.as_posix()
        except ValueError:
            report_path = Path(report.report_path).name
        self._save_run(
            replace(
                run,
                vision_report_path=report_path,
                updated_at=_now(),
            )
        )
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
        try:
            run = RuntimeRun.from_dict(data)
        except (TypeError, ValueError) as exc:
            raise RuntimeFailure(f"runtime run is malformed: {run_id}: {exc}") from exc
        if run.run_id != run_id:
            raise RuntimeFailure(f"runtime run id mismatch: {run_id}")
        if run.backend not in {"container", "host"}:
            raise RuntimeFailure(f"runtime run has an invalid backend: {run.backend}")
        if run.side not in {"client", "server"}:
            raise RuntimeFailure(f"runtime run has an invalid side: {run.side}")
        _validate_world_name(run.world_name)
        expected = (self.runs_root / run_id).resolve()
        runtime_dir = Path(run.runtime_dir).expanduser().resolve()
        if runtime_dir != expected:
            raise RuntimeFailure(
                f"runtime directory does not match run id: {run.runtime_dir}"
            )
        snapshot = (runtime_dir / run.project_snapshot).resolve()
        if not snapshot.is_relative_to(runtime_dir):
            raise RuntimeFailure(
                "runtime project snapshot escapes the runtime directory"
            )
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
    def _copy_mod_jars(
        snapshot: Path, mod_jars: tuple[str | Path, ...]
    ) -> tuple[str, ...]:
        if not mod_jars:
            return ()
        snapshot = snapshot.resolve()
        mods_dir = (snapshot / "run" / "mods").resolve()
        if not mods_dir.is_relative_to(snapshot):
            raise RuntimeFailure("runtime mods directory escapes the project snapshot")
        try:
            mods_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise RuntimeFailure(f"cannot create runtime mods directory: {exc}") from exc
        copied: list[str] = []
        for index, item in enumerate(mod_jars, start=1):
            raw = Path(item).expanduser()
            try:
                resolved = raw.resolve(strict=True)
            except OSError as exc:
                raise RuntimeFailure(f"mod JAR not found: {raw}") from exc
            if not resolved.is_file():
                raise RuntimeFailure(f"mod JAR is not a file: {raw}")
            if resolved.suffix.lower() != ".jar":
                raise RuntimeFailure(f"mod JAR must end with .jar: {raw}")
            try:
                size = resolved.stat().st_size
            except OSError as exc:
                raise RuntimeFailure(f"cannot inspect mod JAR {raw}: {exc}") from exc
            if size <= 0:
                raise RuntimeFailure(f"mod JAR is empty: {raw}")
            if size > _MOD_JAR_MAX_BYTES:
                raise RuntimeFailure(
                    f"mod JAR is too large ({size} bytes); limit is "
                    f"{_MOD_JAR_MAX_BYTES}"
                )
            stem = re.sub(r"[^A-Za-z0-9_.-]", "_", resolved.stem)[:100] or "mod"
            target = mods_dir / f"mod-{index:02d}-{stem}.jar"
            try:
                shutil.copy2(resolved, target)
            except OSError as exc:
                raise RuntimeFailure(f"cannot copy mod JAR {raw}: {exc}") from exc
            copied.append(target.relative_to(snapshot).as_posix())
        return tuple(copied)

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
