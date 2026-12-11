"""Data models for safe Gradle build inspection and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class JavaInfo:
    home: str | None
    java_path: str | None
    javac_path: str | None
    version: str
    major: int | None
    version_source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "java_path": self.java_path,
            "javac_path": self.javac_path,
            "version": self.version,
            "major": self.major,
            "version_source": self.version_source,
        }


@dataclass(frozen=True)
class GradleInfo:
    wrapper_path: str | None
    wrapper_executable: bool
    wrapper_version: str
    wrapper_version_source: str
    gradle_path: str | None
    gradle_version: str
    gradle_version_source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "wrapper_path": self.wrapper_path,
            "wrapper_executable": self.wrapper_executable,
            "wrapper_version": self.wrapper_version,
            "wrapper_version_source": self.wrapper_version_source,
            "gradle_path": self.gradle_path,
            "gradle_version": self.gradle_version,
            "gradle_version_source": self.gradle_version_source,
        }


@dataclass(frozen=True)
class BuildEnvironment:
    project_name: str
    loader: str
    minecraft_version: str
    loader_version: str
    build_files: tuple[str, ...]
    source_roots: tuple[str, ...]
    java: JavaInfo
    gradle: GradleInfo
    required_java: int | None
    java_compatible: bool | None
    missing_dependencies: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def gradle_executable(self) -> str | None:
        if self.gradle.wrapper_path and self.gradle.wrapper_executable:
            return self.gradle.wrapper_path
        return self.gradle.gradle_path

    @property
    def gradle_source(self) -> str:
        if self.gradle.wrapper_path and self.gradle.wrapper_executable:
            return "wrapper"
        if self.gradle.gradle_path:
            return "gradle"
        return "missing"

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "build_files": list(self.build_files),
            "source_roots": list(self.source_roots),
            "java": self.java.to_dict(),
            "gradle": self.gradle.to_dict(),
            "required_java": self.required_java,
            "java_compatible": self.java_compatible,
            "gradle_source": self.gradle_source,
            "missing_dependencies": list(self.missing_dependencies),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }


@dataclass(frozen=True)
class BuildDiagnostic:
    severity: str
    category: str
    message: str
    file: str | None = None
    line: int | None = None
    column: int | None = None
    suggestion: str = ""
    source_excerpt: str | None = None
    inside_project: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "suggestion": self.suggestion,
            "source_excerpt": self.source_excerpt,
            "inside_project": self.inside_project,
        }


@dataclass(frozen=True)
class BuildReport:
    run_id: str
    created_at: str
    project_root: str
    project_name: str
    loader: str
    minecraft_version: str
    loader_version: str
    tasks: tuple[str, ...]
    command: tuple[str, ...]
    returncode: int
    duration_seconds: float
    timed_out: bool
    stdout_truncated: bool
    stderr_truncated: bool
    gradle_confirmed: bool
    success: bool
    diagnostics: tuple[BuildDiagnostic, ...] = ()
    warnings: tuple[str, ...] = ()
    environment: dict[str, Any] = field(default_factory=dict)
    report_path: str = ""
    stdout_path: str = ""
    stderr_path: str = ""

    @property
    def status(self) -> str:
        if self.success:
            return "succeeded"
        if self.timed_out:
            return "timed_out"
        if self.returncode == 0 and not self.gradle_confirmed:
            return "unconfirmed"
        return "failed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "project_root": self.project_root,
            "project_name": self.project_name,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "tasks": list(self.tasks),
            "command": list(self.command),
            "returncode": self.returncode,
            "duration_seconds": self.duration_seconds,
            "timed_out": self.timed_out,
            "stdout_truncated": self.stdout_truncated,
            "stderr_truncated": self.stderr_truncated,
            "gradle_confirmed": self.gradle_confirmed,
            "success": self.success,
            "status": self.status,
            "diagnostics": [item.to_dict() for item in self.diagnostics],
            "warnings": list(self.warnings),
            "environment": self.environment,
            "report_path": self.report_path,
            "stdout_path": self.stdout_path,
            "stderr_path": self.stderr_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BuildReport":
        diagnostics = tuple(
            BuildDiagnostic(
                severity=str(item.get("severity", "error")),
                category=str(item.get("category", "unknown")),
                message=str(item.get("message", "")),
                file=item.get("file"),
                line=item.get("line"),
                column=item.get("column"),
                suggestion=str(item.get("suggestion", "")),
                source_excerpt=item.get("source_excerpt"),
                inside_project=bool(item.get("inside_project", True)),
            )
            for item in data.get("diagnostics", [])
            if isinstance(item, dict)
        )
        return cls(
            run_id=str(data.get("run_id", "")),
            created_at=str(data.get("created_at", "")),
            project_root=str(data.get("project_root", "")),
            project_name=str(data.get("project_name", "")),
            loader=str(data.get("loader", "")),
            minecraft_version=str(data.get("minecraft_version", "")),
            loader_version=str(data.get("loader_version", "")),
            tasks=tuple(str(item) for item in data.get("tasks", [])),
            command=tuple(str(item) for item in data.get("command", [])),
            returncode=int(data.get("returncode", -1)),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
            timed_out=bool(data.get("timed_out", False)),
            stdout_truncated=bool(data.get("stdout_truncated", False)),
            stderr_truncated=bool(data.get("stderr_truncated", False)),
            gradle_confirmed=bool(data.get("gradle_confirmed", False)),
            success=bool(data.get("success", False)),
            diagnostics=diagnostics,
            warnings=tuple(str(item) for item in data.get("warnings", [])),
            environment=(
                data.get("environment", {})
                if isinstance(data.get("environment"), dict)
                else {}
            ),
            report_path=str(data.get("report_path", "")),
            stdout_path=str(data.get("stdout_path", "")),
            stderr_path=str(data.get("stderr_path", "")),
        )

    def to_markdown(self) -> str:
        lines = [
            f"# Build {self.status}",
            "",
            f"- Project: `{self.project_name}`",
            f"- Loader: `{self.loader}` {self.loader_version}".rstrip(),
            f"- Minecraft: `{self.minecraft_version}`",
            f"- Tasks: {', '.join(f'`{task}`' for task in self.tasks)}",
            f"- Exit code: `{self.returncode}`",
            f"- Duration: `{self.duration_seconds:.3f}s`",
            f"- Gradle confirmed: `{self.gradle_confirmed}`",
            f"- Report: `{self.report_path}`",
        ]
        if self.timed_out:
            lines.append("- Timed out: `true`")
        if self.stdout_truncated or self.stderr_truncated:
            lines.append(
                f"- Output truncated: stdout={self.stdout_truncated}, "
                f"stderr={self.stderr_truncated}"
            )
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {warning}" for warning in self.warnings)
        if self.diagnostics:
            lines.extend(("", "## Diagnostics", ""))
            for item in self.diagnostics:
                location = ""
                if item.file:
                    location = f" `{item.file}`"
                    if item.line is not None:
                        location += f":{item.line}"
                lines.append(f"- **{item.category}** ({item.severity}){location}")
                lines.append(f"  {item.message}")
                if item.suggestion:
                    lines.append(f"  Suggestion: {item.suggestion}")
                if item.source_excerpt:
                    lines.extend(("", "```java", item.source_excerpt, "```", ""))
        else:
            lines.extend(("", "No diagnostics were extracted."))
        return "\n".join(lines).strip() + "\n"
