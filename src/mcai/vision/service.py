"""Vision analysis orchestration, provider selection, and report persistence."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping, Sequence

from mcai.config import Settings
from mcai.errors import VisionError, VisionUnavailable

from .factory import VisionProviderStatus, create_vision_provider, vision_provider_status
from .images import LoadedImage, load_images
from .provider import VisionProvider, VisionTransport
from .report import VisionComparison, VisionReport
from .scene import (
    PROMPT_VERSION,
    build_comparison_prompt,
    build_scene_prompt,
    extract_json_object,
    parse_comparison_payload,
    parse_scene_payload,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class VisionService:
    """Run provider-backed scene analysis and retain structured reports."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider: VisionProvider | None = None,
        env: Mapping[str, str] | None = None,
        transport: VisionTransport | None = None,
    ) -> None:
        self.settings = settings
        self.vision = settings.vision
        self.env = os.environ if env is None else env
        self.report_root = self.vision.report_root.expanduser().resolve()
        self._provider = provider
        self._transport = transport

    def provider_status(self) -> VisionProviderStatus:
        return vision_provider_status(self.vision, env=self.env)

    def _get_provider(self) -> VisionProvider:
        if self._provider is None:
            self._provider = create_vision_provider(
                self.vision, env=self.env, transport=self._transport
            )
        if self._provider is None:
            raise VisionUnavailable(
                "no vision provider is configured; set [vision].provider and "
                "the named API-key environment variable"
            )
        return self._provider

    def load_images(
        self,
        paths: Sequence[str | Path],
        *,
        source: str = "file",
        runtime_run_id: str | None = None,
    ) -> tuple[LoadedImage, ...]:
        if len(paths) > self.vision.max_images:
            raise VisionError(
                f"{len(paths)} images provided; vision.max_images is "
                f"{self.vision.max_images}"
            )
        return load_images(
            paths,
            self.vision,
            source=source,
            runtime_run_id=runtime_run_id,
        )

    def _check_prompt(self, prompt: str | None) -> str:
        text = (prompt or "").strip()
        if len(text) > self.vision.max_prompt_chars:
            raise VisionError(
                f"operator prompt is {len(text)} characters; "
                f"vision.max_prompt_chars is {self.vision.max_prompt_chars}"
            )
        return text

    def analyze(
        self,
        images: Sequence[LoadedImage],
        *,
        prompt: str | None = None,
        output: str | Path | None = None,
    ) -> VisionReport:
        if not images:
            raise VisionError("no images were provided for analysis")
        if len(images) > self.vision.max_images:
            raise VisionError(
                f"{len(images)} images provided; vision.max_images is "
                f"{self.vision.max_images}"
            )
        provider = self._get_provider()
        raw = provider.analyze(
            images,
            build_scene_prompt(self._check_prompt(prompt)),
            max_tokens=self.vision.max_tokens,
            temperature=self.vision.temperature,
        )
        payload = extract_json_object(raw)
        analysis, warnings = parse_scene_payload(payload)
        report = VisionReport(
            report_id=self._new_report_id("scene"),
            kind="scene",
            status="analyzed",
            provider_processed=True,
            provider=provider.name,
            model=provider.model,
            prompt_version=PROMPT_VERSION,
            created_at=_now(),
            images=tuple(image.info for image in images),
            analysis=analysis,
            warnings=warnings,
        )
        return self.save_report(report, output)

    def compare(
        self,
        reference: LoadedImage,
        generated: LoadedImage,
        *,
        prompt: str | None = None,
        output: str | Path | None = None,
    ) -> VisionReport:
        if self.vision.max_images < 2:
            raise VisionError(
                "comparison needs two images; vision.max_images must be at least 2"
            )
        provider = self._get_provider()
        raw = provider.analyze(
            (reference, generated),
            build_comparison_prompt(self._check_prompt(prompt)),
            max_tokens=self.vision.max_tokens,
            temperature=self.vision.temperature,
        )
        payload = extract_json_object(raw)
        parsed, warnings = parse_comparison_payload(payload)
        dimensions_match = (
            reference.info.width == generated.info.width
            and reference.info.height == generated.info.height
        )
        exact_bytes_match = reference.info.sha256 == generated.info.sha256
        notes = (
            "Exact-byte equality is a file check, not a visual similarity metric."
            if exact_bytes_match
            else "No pixel-level similarity metric was computed.",
        )
        comparison = VisionComparison(
            dimensions_match=dimensions_match,
            exact_bytes_match=exact_bytes_match,
            estimated_similarity=parsed.estimated_similarity,
            measured=False,
            similarity_basis="vision_model_estimate",
            notes=notes,
        )
        reference_info = replace(reference.info, role="reference")
        generated_info = replace(generated.info, role="generated")
        report = VisionReport(
            report_id=self._new_report_id("comparison"),
            kind="comparison",
            status="analyzed",
            provider_processed=True,
            provider=provider.name,
            model=provider.model,
            prompt_version=PROMPT_VERSION,
            created_at=_now(),
            images=(reference_info, generated_info),
            analysis=parsed.analysis,
            comparison=comparison,
            differences=parsed.differences,
            warnings=warnings,
        )
        return self.save_report(report, output)

    def save_report(
        self, report: VisionReport, output: str | Path | None = None
    ) -> VisionReport:
        if output is None:
            target = self.report_root / report.report_id / "report.json"
        else:
            raw = Path(output).expanduser()
            if raw.exists() and raw.is_dir():
                target = raw / "report.json"
            elif raw.suffix:
                target = raw
            else:
                target = raw / "report.json"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            saved = report.with_path(str(target))
            target.write_text(
                json.dumps(saved.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            target.with_suffix(".md").write_text(saved.to_markdown(), encoding="utf-8")
        except OSError as exc:
            raise VisionError(f"cannot write vision report {target}: {exc}") from exc
        return saved

    def latest_report(self, path: str | Path | None = None) -> VisionReport:
        if path is None:
            candidates = sorted(self.report_root.glob("*/report.json"))
            if not candidates:
                raise VisionError(f"no vision reports found under {self.report_root}")
            target = candidates[-1]
        else:
            raw = Path(path).expanduser()
            if raw.is_dir():
                target = raw / "report.json"
            else:
                target = raw
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except OSError as exc:
            raise VisionError(f"cannot read vision report {target}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise VisionError(f"vision report is invalid JSON: {target}") from exc
        if not isinstance(data, dict):
            raise VisionError(f"vision report is not a JSON object: {target}")
        return VisionReport.from_dict(data)

    def _new_report_id(self, kind: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        return f"{kind}-{stamp}"
