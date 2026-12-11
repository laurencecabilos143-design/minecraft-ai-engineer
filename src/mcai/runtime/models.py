"""Data models for isolated Minecraft runtime inspection and evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class JavaInstallation:
    """A Java runtime or JDK found on the host."""

    home: str | None
    java_path: str | None
    javac_path: str | None
    version: str
    major: int | None
    source: str
    is_jdk: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "java_path": self.java_path,
            "javac_path": self.javac_path,
            "version": self.version,
            "major": self.major,
            "source": self.source,
            "is_jdk": self.is_jdk,
        }


@dataclass(frozen=True)
class LaunchConfig:
    """A controlled client or server launch workflow."""

    side: str
    task: str
    available: bool
    reason: str
    requires_display: bool
    world_support: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "side": self.side,
            "task": self.task,
            "available": self.available,
            "reason": self.reason,
            "requires_display": self.requires_display,
            "world_support": self.world_support,
        }


@dataclass(frozen=True)
class ContainerEngine:
    """A detected container engine."""

    name: str
    path: str | None
    available: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "available": self.available,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class RuntimeEnvironment:
    """Host/project capabilities relevant to an isolated runtime."""

    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    java_installations: tuple[JavaInstallation, ...]
    selected_java: JavaInstallation | None
    required_java: int | None
    java_compatible: bool | None
    gradle_wrapper: str | None
    gradle_wrapper_executable: bool
    container_engine: ContainerEngine
    image_client: str
    image_server: str
    runtime_root: str
    launch_configs: tuple[LaunchConfig, ...]
    supported_target: bool
    missing_dependencies: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    backend: str = "container"
    host_execution_allowed: bool = False
    display: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "java_installations": [item.to_dict() for item in self.java_installations],
            "selected_java": (
                self.selected_java.to_dict() if self.selected_java is not None else None
            ),
            "required_java": self.required_java,
            "java_compatible": self.java_compatible,
            "gradle_wrapper": self.gradle_wrapper,
            "gradle_wrapper_executable": self.gradle_wrapper_executable,
            "container_engine": self.container_engine.to_dict(),
            "image_client": self.image_client,
            "image_server": self.image_server,
            "runtime_root": self.runtime_root,
            "launch_configs": [item.to_dict() for item in self.launch_configs],
            "supported_target": self.supported_target,
            "missing_dependencies": list(self.missing_dependencies),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "backend": self.backend,
            "host_execution_allowed": self.host_execution_allowed,
            "display": self.display,
        }


@dataclass(frozen=True)
class ScreenshotRecord:
    """A validated screenshot captured from a real runtime process."""

    path: str
    viewpoint: str = "current"
    captured_at: str = ""
    source: str = "minecraft_f2"
    sha256: str = ""
    width: int = 0
    height: int = 0
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "viewpoint": self.viewpoint,
            "captured_at": self.captured_at,
            "source": self.source,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScreenshotRecord":
        return cls(
            path=str(data.get("path", "")),
            viewpoint=str(data.get("viewpoint", "current")),
            captured_at=str(data.get("captured_at", "")),
            source=str(data.get("source", "minecraft_f2")),
            sha256=str(data.get("sha256", "")),
            width=int(data.get("width", 0) or 0),
            height=int(data.get("height", 0) or 0),
            size_bytes=int(data.get("size_bytes", 0) or 0),
        )


@dataclass(frozen=True)
class RuntimeRun:
    """A prepared runtime run stored outside the source project."""

    run_id: str
    project_name: str
    project_root: str
    loader: str
    minecraft_version: str
    loader_version: str
    side: str
    world_name: str
    seed: str
    image: str
    engine: str
    container_name: str
    runtime_dir: str
    project_snapshot: str
    command: tuple[str, ...]
    state: str
    created_at: str
    updated_at: str
    container_id: str | None = None
    launched_at: str | None = None
    stopped_at: str | None = None
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    backend: str = "container"
    pid: int | None = None
    process_start_ticks: int | None = None
    mod_jars: tuple[str, ...] = ()
    screenshots: tuple[ScreenshotRecord, ...] = ()
    capture_status: str = "not_requested"
    capture_notes: tuple[str, ...] = ()
    vision_report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "project_name": self.project_name,
            "project_root": self.project_root,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "side": self.side,
            "world_name": self.world_name,
            "seed": self.seed,
            "image": self.image,
            "engine": self.engine,
            "container_name": self.container_name,
            "runtime_dir": self.runtime_dir,
            "project_snapshot": self.project_snapshot,
            "command": list(self.command),
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "container_id": self.container_id,
            "launched_at": self.launched_at,
            "stopped_at": self.stopped_at,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "backend": self.backend,
            "pid": self.pid,
            "process_start_ticks": self.process_start_ticks,
            "mod_jars": list(self.mod_jars),
            "screenshots": [item.to_dict() for item in self.screenshots],
            "capture_status": self.capture_status,
            "capture_notes": list(self.capture_notes),
            "vision_report_path": self.vision_report_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuntimeRun":
        return cls(
            run_id=str(data.get("run_id", "")),
            project_name=str(data.get("project_name", "")),
            project_root=str(data.get("project_root", "")),
            loader=str(data.get("loader", "")),
            minecraft_version=str(data.get("minecraft_version", "")),
            loader_version=str(data.get("loader_version", "")),
            side=str(data.get("side", "")),
            world_name=str(data.get("world_name", "")),
            seed=str(data.get("seed", "")),
            image=str(data.get("image", "")),
            engine=str(data.get("engine", "")),
            container_name=str(data.get("container_name", "")),
            runtime_dir=str(data.get("runtime_dir", "")),
            project_snapshot=str(data.get("project_snapshot", "")),
            command=tuple(str(item) for item in data.get("command", [])),
            state=str(data.get("state", "unknown")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            container_id=(
                str(data["container_id"]) if data.get("container_id") else None
            ),
            launched_at=(str(data["launched_at"]) if data.get("launched_at") else None),
            stopped_at=(str(data["stopped_at"]) if data.get("stopped_at") else None),
            warnings=tuple(str(item) for item in data.get("warnings", [])),
            errors=tuple(str(item) for item in data.get("errors", [])),
            backend=str(data.get("backend", "container")),
            pid=int(data["pid"]) if data.get("pid") is not None else None,
            process_start_ticks=(
                int(data["process_start_ticks"])
                if data.get("process_start_ticks") is not None
                else None
            ),
            mod_jars=tuple(str(item) for item in data.get("mod_jars", [])),
            screenshots=tuple(
                ScreenshotRecord.from_dict(item)
                for item in data.get("screenshots", [])
                if isinstance(item, dict)
            ),
            capture_status=str(data.get("capture_status", "not_requested")),
            capture_notes=tuple(str(item) for item in data.get("capture_notes", [])),
            vision_report_path=str(data.get("vision_report_path", "")),
        )


@dataclass(frozen=True)
class RuntimeStatus:
    """Live runtime state, without claiming Minecraft itself started."""

    run_id: str
    state: str
    engine: str
    container_id: str | None
    container_started: bool
    container_running: bool
    exit_code: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    oom_killed: bool = False
    message: str = ""
    backend: str = "container"
    process_id: int | None = None
    process_started: bool = False
    process_running: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "state": self.state,
            "engine": self.engine,
            "container_id": self.container_id,
            "container_started": self.container_started,
            "container_running": self.container_running,
            "exit_code": self.exit_code,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "oom_killed": self.oom_killed,
            "message": self.message,
            "backend": self.backend,
            "process_id": self.process_id,
            "process_started": self.process_started,
            "process_running": self.process_running,
        }


@dataclass(frozen=True)
class EvidenceFile:
    path: str
    kind: str
    size_bytes: int
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "size_bytes": self.size_bytes,
            "summary": self.summary,
        }


@dataclass(frozen=True)
class LoadedMod:
    mod_id: str
    version: str
    source: str = "log"

    def to_dict(self) -> dict[str, Any]:
        return {"mod_id": self.mod_id, "version": self.version, "source": self.source}


@dataclass(frozen=True)
class WorldStatus:
    world_name: str
    world_dir: str | None
    level_dat_present: bool
    generated: bool
    loaded: bool
    status: str
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "world_name": self.world_name,
            "world_dir": self.world_dir,
            "level_dat_present": self.level_dat_present,
            "generated": self.generated,
            "loaded": self.loaded,
            "status": self.status,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class RuntimeEvidence:
    """Collected runtime artifacts and conservative world/startup claims."""

    logs: tuple[EvidenceFile, ...]
    crash_reports: tuple[EvidenceFile, ...]
    screenshots: tuple[EvidenceFile, ...]
    loaded_mods: tuple[LoadedMod, ...]
    world: WorldStatus
    minecraft_started: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "logs": [item.to_dict() for item in self.logs],
            "crash_reports": [item.to_dict() for item in self.crash_reports],
            "screenshots": [item.to_dict() for item in self.screenshots],
            "loaded_mods": [item.to_dict() for item in self.loaded_mods],
            "world": self.world.to_dict(),
            "minecraft_started": self.minecraft_started,
        }


@dataclass(frozen=True)
class RuntimeReport:
    run_id: str
    created_at: str
    state: str
    side: str
    loader: str
    minecraft_version: str
    loader_version: str
    container_started: bool
    minecraft_started: bool
    world: WorldStatus
    loaded_mods: tuple[LoadedMod, ...]
    logs: tuple[EvidenceFile, ...]
    crash_reports: tuple[EvidenceFile, ...]
    screenshots: tuple[EvidenceFile, ...]
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    report_path: str = ""
    backend: str = "container"
    process_started: bool = False
    capture_status: str = "not_requested"
    vision_report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "state": self.state,
            "side": self.side,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "container_started": self.container_started,
            "minecraft_started": self.minecraft_started,
            "world": self.world.to_dict(),
            "loaded_mods": [item.to_dict() for item in self.loaded_mods],
            "logs": [item.to_dict() for item in self.logs],
            "crash_reports": [item.to_dict() for item in self.crash_reports],
            "screenshots": [item.to_dict() for item in self.screenshots],
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "report_path": self.report_path,
            "backend": self.backend,
            "process_started": self.process_started,
            "capture_status": self.capture_status,
            "vision_report_path": self.vision_report_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuntimeReport":
        world = data.get("world", {})
        if not isinstance(world, dict):
            world = {}
        return cls(
            run_id=str(data.get("run_id", "")),
            created_at=str(data.get("created_at", "")),
            state=str(data.get("state", "unknown")),
            side=str(data.get("side", "")),
            loader=str(data.get("loader", "")),
            minecraft_version=str(data.get("minecraft_version", "")),
            loader_version=str(data.get("loader_version", "")),
            container_started=bool(data.get("container_started", False)),
            minecraft_started=bool(data.get("minecraft_started", False)),
            world=WorldStatus(
                world_name=str(world.get("world_name", "")),
                world_dir=(str(world["world_dir"]) if world.get("world_dir") else None),
                level_dat_present=bool(world.get("level_dat_present", False)),
                generated=bool(world.get("generated", False)),
                loaded=bool(world.get("loaded", False)),
                status=str(world.get("status", "unknown")),
                evidence=tuple(str(item) for item in world.get("evidence", [])),
            ),
            loaded_mods=tuple(
                LoadedMod(
                    mod_id=str(item.get("mod_id", "")),
                    version=str(item.get("version", "")),
                    source=str(item.get("source", "log")),
                )
                for item in data.get("loaded_mods", [])
                if isinstance(item, dict)
            ),
            logs=tuple(_evidence_from_dict(item) for item in data.get("logs", []) if isinstance(item, dict)),
            crash_reports=tuple(
                _evidence_from_dict(item)
                for item in data.get("crash_reports", [])
                if isinstance(item, dict)
            ),
            screenshots=tuple(
                _evidence_from_dict(item)
                for item in data.get("screenshots", [])
                if isinstance(item, dict)
            ),
            warnings=tuple(str(item) for item in data.get("warnings", [])),
            errors=tuple(str(item) for item in data.get("errors", [])),
            report_path=str(data.get("report_path", "")),
            backend=str(data.get("backend", "container")),
            process_started=bool(data.get("process_started", False)),
            capture_status=str(data.get("capture_status", "not_requested")),
            vision_report_path=str(data.get("vision_report_path", "")),
        )

    def to_markdown(self) -> str:
        lines = [
            f"# Runtime report: {self.run_id}",
            "",
            f"- State: `{self.state}`",
            f"- Backend: `{self.backend}`",
            f"- Side: `{self.side}`",
            f"- Loader: `{self.loader}` {self.loader_version}".rstrip(),
            f"- Minecraft: `{self.minecraft_version}`",
            f"- Container started: `{self.container_started}`",
            f"- Host process started: `{self.process_started}`",
            f"- Screenshot capture: `{self.capture_status}`",
            f"- Vision report: `{self.vision_report_path or 'none'}`",
            f"- Minecraft startup observed: `{self.minecraft_started}`",
            f"- World generation verified: `{self.world.generated}`",
            f"- World status: `{self.world.status}`",
            "",
            "## Evidence",
            "",
            f"- Logs: {len(self.logs)}",
            f"- Crash reports: {len(self.crash_reports)}",
            f"- Screenshots: {len(self.screenshots)}",
            f"- Loaded mods from log: {len(self.loaded_mods)}",
        ]
        if self.world.evidence:
            lines.extend(("", "### World evidence", ""))
            lines.extend(f"- {item}" for item in self.world.evidence)
        if self.logs:
            lines.extend(("", "### Logs", ""))
            for item in self.logs:
                lines.append(f"- `{item.path}` ({item.size_bytes} bytes)")
        if self.crash_reports:
            lines.extend(("", "### Crash reports", ""))
            for item in self.crash_reports:
                lines.append(f"- `{item.path}`: {item.summary}")
        if self.screenshots:
            lines.extend(("", "### Screenshots", ""))
            for item in self.screenshots:
                lines.append(f"- `{item.path}` ({item.size_bytes} bytes)")
        if self.loaded_mods:
            lines.extend(("", "### Loaded mods (from log)", ""))
            for item in self.loaded_mods:
                lines.append(f"- `{item.mod_id}` {item.version}")
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        if self.errors:
            lines.extend(("", "## Errors", ""))
            lines.extend(f"- {item}" for item in self.errors)
        return "\n".join(lines).strip() + "\n"


def _evidence_from_dict(data: dict[str, Any]) -> EvidenceFile:
    return EvidenceFile(
        path=str(data.get("path", "")),
        kind=str(data.get("kind", "")),
        size_bytes=int(data.get("size_bytes", 0)),
        summary=str(data.get("summary", "")),
    )
