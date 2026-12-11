"""Locate screenshots produced by Phase 4 runtime evidence collection."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from mcai.config import Settings
from mcai.errors import VisionError
from mcai.project.detection import inspect_project
from mcai.runtime.evidence import collect_evidence
from mcai.runtime.models import EvidenceFile, RuntimeRun
from mcai.runtime.service import RuntimeService

from .images import LoadedImage, load_image


@dataclass(frozen=True)
class RuntimeScreenshot:
    path: Path
    evidence: EvidenceFile
    run_id: str
    runtime_dir: Path
    side: str
    loader: str
    minecraft_version: str
    loader_version: str

    def to_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "evidence": self.evidence.to_dict(),
            "run_id": self.run_id,
            "runtime_dir": str(self.runtime_dir),
            "side": self.side,
            "loader": self.loader,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
        }


def _load_run_json(runtime_dir: Path) -> RuntimeRun:
    path = runtime_dir / "run.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise VisionError(f"cannot read runtime run file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise VisionError(f"runtime run file is invalid JSON: {path}") from exc
    if not isinstance(data, dict):
        raise VisionError(f"runtime run file is not an object: {path}")
    try:
        return RuntimeRun.from_dict(data)
    except (TypeError, ValueError) as exc:
        raise VisionError(f"runtime run file is malformed: {path}: {exc}") from exc


def runtime_screenshots_from_dir(runtime_dir: str | Path) -> tuple[RuntimeScreenshot, ...]:
    """Read screenshot evidence from one Phase 4 runtime run directory."""
    try:
        root = Path(runtime_dir).expanduser().resolve(strict=True)
    except OSError as exc:
        raise VisionError(f"runtime directory not found: {runtime_dir}") from exc
    if not root.is_dir():
        raise VisionError(f"runtime directory is not a directory: {root}")
    run = _load_run_json(root)
    project = (root / run.project_snapshot).resolve()
    if not project.is_relative_to(root):
        raise VisionError("runtime project snapshot escapes the runtime directory")
    evidence = collect_evidence(run, root)
    screenshots: list[RuntimeScreenshot] = []
    for item in evidence.screenshots:
        path = (root / item.path).resolve()
        if not path.is_relative_to(root):
            raise VisionError("runtime screenshot path escapes the runtime directory")
        screenshots.append(
            RuntimeScreenshot(
                path=path,
                evidence=item,
                run_id=run.run_id,
                runtime_dir=root,
                side=run.side,
                loader=run.loader,
                minecraft_version=run.minecraft_version,
                loader_version=run.loader_version,
            )
        )
    return tuple(screenshots)


def runtime_screenshots_for_project(
    project_path: str | Path,
    settings: Settings,
    *,
    run_id: str | None = None,
) -> tuple[RuntimeScreenshot, ...]:
    """Resolve the latest or selected Phase 4 run for a project."""
    project = inspect_project(project_path)
    run = RuntimeService(project, settings).load_run(run_id)
    return runtime_screenshots_from_dir(run.runtime_dir)


def load_runtime_images(
    screenshots: tuple[RuntimeScreenshot, ...],
    settings: Settings,
) -> tuple[LoadedImage, ...]:
    if not screenshots:
        raise VisionError("the selected runtime run has no screenshot evidence")
    if len(screenshots) > settings.vision.max_images:
        raise VisionError(
            f"runtime run has {len(screenshots)} screenshots; "
            f"vision.max_images is {settings.vision.max_images}"
        )
    return tuple(
        load_image(
            shot.path,
            settings.vision,
            source="runtime",
            runtime_run_id=shot.run_id,
            display_path=shot.evidence.path,
        )
        for shot in screenshots
    )
