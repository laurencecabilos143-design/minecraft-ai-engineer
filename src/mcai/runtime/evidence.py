"""Collect logs, crash reports, mod evidence, world state, and screenshots."""

from __future__ import annotations

import re
from pathlib import Path

from mcai.build.redaction import redact_build_output
from mcai.errors import RuntimeFailure

from .models import (
    EvidenceFile,
    LoadedMod,
    RuntimeEvidence,
    RuntimeRun,
    WorldStatus,
)

_MAX_LOG_BYTES = 5_000_000
_MAX_SUMMARY_CHARS = 500
_MAX_MODS = 500

_MINECRAFT_START_RE = re.compile(
    r"(Starting minecraft server version|Minecraft Version:|Setting user:|"
    r"Backend library: LWJGL|Loading Minecraft)",
    re.IGNORECASE,
)
_WORLD_LOG_RE = re.compile(
    r"(Preparing start region|Preparing spawn area|Done \(|Saving chunks|"
    r"World generation)",
    re.IGNORECASE,
)
_WORLD_DONE_RE = re.compile(r"(Done \(|Saving chunks)", re.IGNORECASE)
_LOADING_MODS_RE = re.compile(r"Loading\s+(\d+)\s+mods", re.IGNORECASE)
_MOD_LINE_RE = re.compile(r"^\s*-\s*([A-Za-z0-9_.-]+)\s+(\S+)")


def _read_text(path: Path, limit: int = _MAX_LOG_BYTES) -> str:
    try:
        if path.stat().st_size > limit:
            with path.open("r", encoding="utf-8", errors="replace") as handle:
                return handle.read(limit)
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _relative(runtime_dir: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(runtime_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _evidence(
    runtime_dir: Path,
    path: Path,
    kind: str,
    *,
    summary: str = "",
) -> EvidenceFile:
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return EvidenceFile(
        path=_relative(runtime_dir, path),
        kind=kind,
        size_bytes=size,
        summary=redact_build_output(summary)[:_MAX_SUMMARY_CHARS],
    )


def _files(
    runtime_dir: Path,
    roots: tuple[Path, ...],
    patterns: tuple[str, ...],
    *,
    kind: str,
    limit: int = 100,
) -> tuple[EvidenceFile, ...]:
    seen: set[str] = set()
    items: list[EvidenceFile] = []
    for root in roots:
        if not root.is_dir():
            continue
        for pattern in patterns:
            for path in sorted(root.glob(pattern)):
                try:
                    resolved = path.resolve()
                except OSError:
                    continue
                if not resolved.is_relative_to(runtime_dir) or not resolved.is_file():
                    continue
                key = str(resolved)
                if key in seen:
                    continue
                seen.add(key)
                summary = ""
                if kind == "crash_report":
                    summary = _crash_summary(resolved)
                items.append(_evidence(runtime_dir, resolved, kind, summary=summary))
                if len(items) >= limit:
                    return tuple(items)
    return tuple(items)


def _crash_summary(path: Path) -> str:
    text = _read_text(path, limit=4096)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return " | ".join(lines[:2])


def parse_loaded_mods(log_text: str) -> tuple[LoadedMod, ...]:
    """Parse mod list lines that follow a Forge/NeoForge 'Loading N mods' marker."""
    mods: list[LoadedMod] = []
    seen: set[tuple[str, str]] = set()
    in_list = False
    for line in log_text.splitlines():
        if _LOADING_MODS_RE.search(line):
            in_list = True
            continue
        if not in_list:
            continue
        match = _MOD_LINE_RE.match(line)
        if not match:
            if line.strip() and not line.startswith((" ", "\t")):
                in_list = False
            continue
        mod_id, version = match.group(1), match.group(2)
        key = (mod_id, version)
        if key not in seen:
            seen.add(key)
            mods.append(LoadedMod(mod_id=mod_id, version=version, source="log"))
        if len(mods) >= _MAX_MODS:
            break
    return tuple(mods)


def _world_candidates(run: RuntimeRun, project: Path) -> tuple[Path, ...]:
    run_dir = project / "run"
    if run.side == "server":
        return (
            run_dir / "world" / run.world_name,
            run_dir / "world",
        )
    return (
        run_dir / "saves" / run.world_name,
        run_dir / "saves",
    )


def detect_world(
    run: RuntimeRun,
    runtime_dir: Path,
    project: Path,
    log_text: str,
) -> WorldStatus:
    world_dir: Path | None = None
    level_dat: Path | None = None
    for candidate in _world_candidates(run, project):
        if candidate.is_dir() and (candidate / "level.dat").is_file():
            world_dir = candidate
            level_dat = candidate / "level.dat"
            break
    if world_dir is None:
        for candidate in _world_candidates(run, project):
            if candidate.is_dir():
                world_dir = candidate
                break

    level_present = bool(level_dat and level_dat.is_file() and level_dat.stat().st_size > 0)
    log_world = bool(_WORLD_LOG_RE.search(log_text))
    log_done = bool(_WORLD_DONE_RE.search(log_text))
    generated = level_present and log_world
    loaded = generated and log_done

    evidence: list[str] = []
    if level_present:
        evidence.append(f"level.dat present: {_relative(runtime_dir, level_dat)}")
    if log_world:
        evidence.append("world-generation log marker observed")
    if log_done:
        evidence.append("world-ready log marker observed")
    if not level_present and log_world:
        evidence.append("world log marker exists but level.dat is missing")

    if generated and loaded:
        status = "verified"
    elif generated:
        status = "generated_unloaded"
    elif level_present:
        status = "data_present_unverified"
    elif log_world:
        status = "log_only_unverified"
    else:
        status = "not_found"

    return WorldStatus(
        world_name=run.world_name,
        world_dir=(
            _relative(runtime_dir, world_dir) if world_dir is not None else None
        ),
        level_dat_present=level_present,
        generated=generated,
        loaded=loaded,
        status=status,
        evidence=tuple(redact_build_output(item) for item in evidence),
    )


def collect_evidence(
    run: RuntimeRun, runtime_dir: Path, *, screenshots: bool = True
) -> RuntimeEvidence:
    """Read bounded evidence from a runtime directory and its project snapshot."""
    runtime_dir = runtime_dir.resolve()
    project = (runtime_dir / run.project_snapshot).resolve()
    if not project.is_relative_to(runtime_dir):
        raise RuntimeFailure("runtime project snapshot escapes the runtime directory")
    log_roots = (
        runtime_dir / "logs",
        project / "run" / "logs",
        project / "logs",
    )
    crash_roots = (
        runtime_dir / "crash-reports",
        project / "run" / "crash-reports",
        project / "crash-reports",
    )
    screenshot_roots = (
        runtime_dir / "screenshots",
        project / "run" / "screenshots",
        project / "screenshots",
    )

    logs = _files(
        runtime_dir,
        log_roots,
        ("latest.log", "debug.log", "*.log"),
        kind="log",
    )
    crash_reports = _files(
        runtime_dir,
        crash_roots,
        ("*.txt", "crash-*.txt"),
        kind="crash_report",
    )
    screenshot_files = (
        _files(
            runtime_dir,
            screenshot_roots,
            ("*.png", "*.jpg", "*.jpeg"),
            kind="screenshot",
        )
        if screenshots
        else ()
    )
    if screenshot_files:
        # The runtime copy and the project snapshot can contain the same
        # Minecraft screenshot; the runtime copy is listed first.
        seen_names: set[str] = set()
        unique_screenshots = []
        for item in screenshot_files:
            name = Path(item.path).name
            if name in seen_names:
                continue
            seen_names.add(name)
            unique_screenshots.append(item)
        screenshot_files = tuple(unique_screenshots)

    log_text = ""
    for item in logs:
        path = runtime_dir / item.path
        log_text += "\n" + _read_text(path)
        if len(log_text) >= _MAX_LOG_BYTES:
            log_text = log_text[:_MAX_LOG_BYTES]
            break

    world = detect_world(run, runtime_dir, project, log_text)
    return RuntimeEvidence(
        logs=logs,
        crash_reports=crash_reports,
        screenshots=screenshot_files,
        loaded_mods=parse_loaded_mods(log_text),
        world=world,
        minecraft_started=bool(_MINECRAFT_START_RE.search(log_text)),
    )
