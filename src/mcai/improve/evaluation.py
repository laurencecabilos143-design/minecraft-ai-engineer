"""Visual evaluation that separates measurements from model estimates."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, Sequence

from mcai.config import Settings
from mcai.errors import VisionError, VisionUnavailable
from mcai.project.models import ProjectInfo
from mcai.runtime.service import RuntimeService
from mcai.vision.runtime import load_runtime_images, runtime_screenshots_from_dir
from mcai.vision.service import VisionService

from .models import VisualEvaluation

_LIMITATIONS = (
    "Visual statements are model-generated observations unless an independent measurement is recorded.",
    "Similarity is an estimate unless the report explicitly marks it measured.",
    "No pixel-perfect or objective similarity is claimed.",
)
_VISUAL_PROMPT = (
    "Evaluate tree shapes and placement, forest density, vegetation, mountains and "
    "cliffs, rivers, streams, waterfalls, and overall terrain composition. Separate "
    "what is directly visible from what is guessed. Do not claim objective similarity "
    "unless a measurement is provided."
)


class VisualEvaluator:
    """Evaluate existing Phase 6 screenshots with the Phase 5 vision system."""

    def __init__(
        self,
        project: ProjectInfo,
        settings: Settings,
        *,
        runtime_service: RuntimeService | None = None,
        vision_service: VisionService | None = None,
        vision_provider: object | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.project = project
        self.settings = settings
        self.env = os.environ if env is None else env
        self.vision_provider = vision_provider
        self.runtime_service = runtime_service or RuntimeService(
            project,
            settings,
            env=self.env,
            vision_provider=vision_provider,
        )
        self.vision_service = vision_service or VisionService(
            settings,
            provider=vision_provider,  # type: ignore[arg-type]
            env=self.env,
        )

    def evaluate(
        self,
        runtime_run_id: str | None,
        *,
        references: Sequence[str | Path] = (),
        prompt: str | None = None,
    ) -> VisualEvaluation:
        reference_paths = tuple(str(Path(item).expanduser()) for item in references)
        if not runtime_run_id:
            return VisualEvaluation(
                status="not_run",
                reference_images=reference_paths,
                limitations=(
                    "No runtime run was supplied; no Minecraft screenshot evaluation was performed.",
                    *_LIMITATIONS,
                ),
            )
        selected_prompt = prompt or _VISUAL_PROMPT
        try:
            run = self.runtime_service.load_run(runtime_run_id)
            screenshots = runtime_screenshots_from_dir(run.runtime_dir)
            images = load_runtime_images(screenshots, self.settings)
        except Exception as exc:
            return VisualEvaluation(
                status="unavailable",
                runtime_run_id=runtime_run_id,
                warnings=(f"Runtime screenshot evaluation is unavailable: {exc}",),
                limitations=_LIMITATIONS,
            )
        if not images:
            return VisualEvaluation(
                status="not_run",
                runtime_run_id=runtime_run_id,
                reference_images=reference_paths,
                warnings=(
                    "The runtime run has no validated screenshots; no visual claim is made.",
                ),
                limitations=_LIMITATIONS,
            )

        report_paths: list[str] = []
        warnings: list[str] = []
        comparisons = []
        try:
            if references:
                generated = images[0]
                for index, reference in enumerate(references, start=1):
                    loaded = self.vision_service.load_images(
                        [reference], source="reference"
                    )
                    report = self.vision_service.compare(
                        loaded[0],
                        generated,
                        prompt=selected_prompt,
                        output=Path(run.runtime_dir) / f"vision-comparison-{index}.json",
                    )
                    report_paths.append(report.report_path)
                    warnings.extend(report.warnings)
                    if report.comparison is not None:
                        comparisons.append(report)
            else:
                report = self.vision_service.analyze(
                    images,
                    prompt=selected_prompt,
                    output=Path(run.runtime_dir) / "vision-report.json",
                )
                report_paths.append(report.report_path)
                warnings.extend(report.warnings)
                comparisons.append(report)
        except VisionUnavailable as exc:
            return VisualEvaluation(
                status="unavailable",
                runtime_run_id=runtime_run_id,
                screenshots=tuple(str(image.info.path) for image in images),
                reference_images=reference_paths,
                warnings=(str(exc),),
                limitations=_LIMITATIONS,
            )
        except (VisionError, OSError) as exc:
            return VisualEvaluation(
                status="failed",
                runtime_run_id=runtime_run_id,
                screenshots=tuple(str(image.info.path) for image in images),
                reference_images=reference_paths,
                warnings=(f"Vision evaluation failed: {exc}",),
                limitations=_LIMITATIONS,
            )

        measured = {
            "screenshot_count": len(images),
            "screenshots": [
                {
                    "path": str(image.info.path),
                    "width": image.info.width,
                    "height": image.info.height,
                    "sha256": image.info.sha256,
                    "source": image.info.source,
                }
                for image in images
            ],
        }
        estimates: dict[str, object] = {
            "measured": False,
            "similarity_is_estimate": True,
            "provider": comparisons[0].provider if comparisons else "",
            "model": comparisons[0].model if comparisons else "",
            "observations": sum(
                len(item.analysis.observations) for item in comparisons
            ),
            "guesses": sum(len(item.analysis.guesses) for item in comparisons),
            "problems": sum(len(item.analysis.problems) for item in comparisons),
            "suggestions": sum(len(item.analysis.suggestions) for item in comparisons),
        }
        if comparisons:
            comparison = comparisons[0].comparison
            if comparison is not None:
                measured["dimensions_match"] = comparison.dimensions_match
                measured["exact_bytes_match"] = comparison.exact_bytes_match
                estimates["estimated_similarity"] = comparison.estimated_similarity
                estimates["similarity_basis"] = comparison.similarity_basis
                estimates["measured"] = comparison.measured
            estimates["differences"] = len(comparisons[0].differences)
        return VisualEvaluation(
            status="analyzed",
            runtime_run_id=runtime_run_id,
            screenshots=tuple(str(image.info.path) for image in images),
            reference_images=reference_paths,
            report_paths=tuple(report_paths),
            measured=measured,
            estimates=estimates,
            warnings=tuple(dict.fromkeys(warnings)),
            limitations=_LIMITATIONS,
        )
