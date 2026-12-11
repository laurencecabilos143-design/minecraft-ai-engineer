"""Extract actionable diagnostics from Gradle and Java compiler output."""

from __future__ import annotations

import re
from pathlib import Path

from mcai.project.models import redact_build_text

from .models import BuildDiagnostic

_MAX_SOURCE_BYTES = 2_000_000

_JAVA_ERROR_RE = re.compile(
    r"^(?P<file>[^:\n]+\.java):(?P<line>\d+):"
    r"(?:(?P<column>\d+):)?\s*(?P<severity>error|warning):\s*(?P<message>.+)$"
)
_JAVA_LOCATION_RE = re.compile(
    r"^(?P<file>[^:\n]+\.java):(?P<line>\d+):\s*(?P<message>.+)$"
)
_KOTLIN_ERROR_RE = re.compile(
    r"^[ew]:\s+file://(?P<file>.+?\.kt):\s+"
    r"\((?P<line>\d+),\s*(?P<column>\d+)\):\s*(?P<message>.+)$"
)
_GENERIC_ERROR_RE = re.compile(r"^\s*error:\s*(?P<message>.+)$", re.IGNORECASE)

_SUGGESTIONS = {
    "java_compilation": (
        "Check the symbol, import, and method signature. Verify the API exists for "
        "this Minecraft/loader version with `mcai code explain --research`."
    ),
    "missing_dependency": (
        "Check the dependency coordinate, version, and repository. Run "
        "`mcai build inspect` and confirm the local Gradle cache or network access."
    ),
    "java_compatibility": (
        "Use the Java version required by the Minecraft version, or configure a "
        "Gradle toolchain. Forge 1.20.1 expects Java 17; NeoForge 1.21.1 expects Java 21."
    ),
    "gradle_configuration": (
        "Inspect build.gradle(.kts), settings.gradle(.kts), and the Gradle wrapper. "
        "Re-run the same task with --stacktrace for the failing plugin or script line."
    ),
    "timeout": (
        "Increase --timeout or run a narrower task such as compileJava. Check network "
        "access and whether Gradle is waiting for a dependency download."
    ),
    "unknown": "Inspect the saved build logs and the Gradle report for the failing step.",
}


def _source_details(
    root: Path, raw_file: str, line: int | None
) -> tuple[str | None, bool, str | None]:
    root = root.resolve()
    candidate = Path(raw_file)
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    try:
        relative = resolved.relative_to(root).as_posix()
    except ValueError:
        return raw_file, False, None
    if line is None or not resolved.is_file():
        return relative, True, None
    try:
        if resolved.stat().st_size > _MAX_SOURCE_BYTES:
            return relative, True, None
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return relative, True, None
    start = max(1, line - 2)
    end = min(len(lines), line + 2)
    excerpt = "\n".join(f"{number}: {lines[number - 1]}" for number in range(start, end + 1))
    return relative, True, redact_build_text(excerpt) or None


def _make(
    root: Path,
    *,
    severity: str,
    category: str,
    message: str,
    file: str | None = None,
    line: int | None = None,
    column: int | None = None,
) -> BuildDiagnostic:
    relative, inside, excerpt = (
        _source_details(root, file, line) if file else (None, True, None)
    )
    return BuildDiagnostic(
        severity=severity,
        category=category,
        message=message.strip(),
        file=relative,
        line=line,
        column=column,
        suggestion=_SUGGESTIONS.get(category, _SUGGESTIONS["unknown"]),
        source_excerpt=excerpt,
        inside_project=inside,
    )


def analyze_build_output(
    output: str,
    project_root: str | Path,
    *,
    timed_out: bool = False,
) -> tuple[BuildDiagnostic, ...]:
    """Parse compiler and Gradle failures, with source lines when available."""
    root = Path(project_root)
    diagnostics: list[BuildDiagnostic] = []
    seen: set[tuple[str, str | None, int | None, str]] = set()

    def add(item: BuildDiagnostic) -> None:
        key = (item.category, item.file, item.line, item.message)
        if key in seen:
            return
        seen.add(key)
        diagnostics.append(item)

    if timed_out:
        add(
            _make(
                root,
                severity="error",
                category="timeout",
                message="Gradle build timed out before completion.",
            )
        )

    for raw_line in output.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        match = _JAVA_ERROR_RE.match(line)
        if match:
            add(
                _make(
                    root,
                    severity=match.group("severity"),
                    category="java_compilation",
                    message=match.group("message"),
                    file=match.group("file"),
                    line=int(match.group("line")),
                    column=int(match.group("column")) if match.group("column") else None,
                )
            )
            continue
        match = _KOTLIN_ERROR_RE.match(line)
        if match:
            add(
                _make(
                    root,
                    severity="warning" if line.startswith("w:") else "error",
                    category="java_compilation",
                    message=match.group("message"),
                    file=match.group("file"),
                    line=int(match.group("line")),
                    column=int(match.group("column")),
                )
            )
            continue
        match = _JAVA_LOCATION_RE.match(line)
        if match:
            add(
                _make(
                    root,
                    severity="error",
                    category="java_compilation",
                    message=match.group("message"),
                    file=match.group("file"),
                    line=int(match.group("line")),
                )
            )
            continue

        lower = line.lower()
        if any(
            marker in lower
            for marker in (
                "could not resolve",
                "could not find",
                "could not download",
                "failed to resolve",
            )
        ):
            add(
                _make(
                    root,
                    severity="error",
                    category="missing_dependency",
                    message=line.strip(),
                )
            )
        elif any(
            marker in lower
            for marker in (
                "unsupported class file major version",
                "unsupported java",
                "requires java",
                "no matching toolchains",
                "invalid source release",
                "could not determine java version",
                "java_home",
            )
        ):
            add(
                _make(
                    root,
                    severity="error",
                    category="java_compatibility",
                    message=line.strip(),
                )
            )
        elif any(
            marker in lower
            for marker in (
                "what went wrong:",
                "failure: build failed",
                "a problem occurred configuring",
                "a problem occurred evaluating",
                "execution failed for task",
            )
        ):
            add(
                _make(
                    root,
                    severity="error",
                    category="gradle_configuration",
                    message=line.strip(),
                )
            )
        else:
            match = _GENERIC_ERROR_RE.match(line)
            if match:
                add(
                    _make(
                        root,
                        severity="error",
                        category="java_compilation",
                        message=match.group("message"),
                    )
                )

    return tuple(diagnostics)


def diagnostics_query(diagnostics: tuple[BuildDiagnostic, ...], *, limit: int = 3) -> str:
    """Build a compact research query from the most important diagnostics."""
    words: list[str] = []
    seen: set[str] = set()
    for item in diagnostics[:limit]:
        parts = [item.category.replace("_", " "), item.message]
        if item.file:
            parts.append(Path(item.file).stem)
        for part in parts:
            for word in re.split(r"[^A-Za-z0-9_.]+", part):
                if word and word.casefold() not in seen:
                    seen.add(word.casefold())
                    words.append(word)
    return " ".join(words[:32])
