"""Structured, serialisable visual-analysis reports."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from .images import ImageInfo
from .scene import SceneAnalysis, VisualDifference


@dataclass(frozen=True)
class VisionComparison:
    dimensions_match: bool
    exact_bytes_match: bool
    estimated_similarity: float | None
    measured: bool = False
    similarity_basis: str = "vision_model_estimate"
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimensions_match": self.dimensions_match,
            "exact_bytes_match": self.exact_bytes_match,
            "estimated_similarity": self.estimated_similarity,
            "measured": self.measured,
            "similarity_basis": self.similarity_basis,
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisionComparison":
        similarity = data.get("estimated_similarity")
        return cls(
            dimensions_match=bool(data.get("dimensions_match", False)),
            exact_bytes_match=bool(data.get("exact_bytes_match", False)),
            estimated_similarity=(
                float(similarity) if isinstance(similarity, (int, float)) else None
            ),
            measured=bool(data.get("measured", False)),
            similarity_basis=str(
                data.get("similarity_basis", "vision_model_estimate")
            ),
            notes=tuple(str(item) for item in data.get("notes", [])),
        )


@dataclass(frozen=True)
class VisionReport:
    report_id: str
    kind: str
    status: str
    provider_processed: bool
    provider: str
    model: str
    prompt_version: str
    created_at: str
    images: tuple[ImageInfo, ...]
    analysis: SceneAnalysis
    comparison: VisionComparison | None = None
    differences: tuple[VisualDifference, ...] = ()
    warnings: tuple[str, ...] = ()
    report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "kind": self.kind,
            "status": self.status,
            "provider_processed": self.provider_processed,
            "provider": self.provider,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "created_at": self.created_at,
            "images": [item.to_dict() for item in self.images],
            "analysis": self.analysis.to_dict(),
            "comparison": self.comparison.to_dict() if self.comparison else None,
            "differences": [item.to_dict() for item in self.differences],
            "warnings": list(self.warnings),
            "report_path": self.report_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisionReport":
        analysis_data = data.get("analysis", {})
        if not isinstance(analysis_data, dict):
            analysis_data = {}
        comparison_data = data.get("comparison")
        return cls(
            report_id=str(data.get("report_id", "")),
            kind=str(data.get("kind", "scene")),
            status=str(data.get("status", "not_analyzed")),
            provider_processed=bool(data.get("provider_processed", False)),
            provider=str(data.get("provider", "")),
            model=str(data.get("model", "")),
            prompt_version=str(data.get("prompt_version", "")),
            created_at=str(data.get("created_at", "")),
            images=tuple(
                ImageInfo.from_dict(item)
                for item in data.get("images", [])
                if isinstance(item, dict)
            ),
            analysis=SceneAnalysis.from_dict(analysis_data),
            comparison=(
                VisionComparison.from_dict(comparison_data)
                if isinstance(comparison_data, dict)
                else None
            ),
            differences=tuple(
                VisualDifference.from_dict(item)
                for item in data.get("differences", [])
                if isinstance(item, dict)
            ),
            warnings=tuple(str(item) for item in data.get("warnings", [])),
            report_path=str(data.get("report_path", "")),
        )

    def with_path(self, path: str) -> "VisionReport":
        return replace(self, report_path=path)

    def to_markdown(self) -> str:
        lines = [
            f"# Visual analysis report: {self.report_id}",
            "",
            f"- Status: `{self.status}`",
            f"- Provider processed images: `{self.provider_processed}`",
            f"- Provider: `{self.provider}`",
            f"- Model: `{self.model}`",
            f"- Prompt version: `{self.prompt_version}`",
            f"- Created: `{self.created_at}`",
            f"- Kind: `{self.kind}`",
        ]
        if self.analysis.summary:
            lines.extend(("", "## Summary", "", self.analysis.summary))

        lines.extend(("", "## Observed features", ""))
        if self.analysis.observations:
            for item in self.analysis.observations:
                confidence = "unknown" if item.confidence is None else f"{item.confidence:.2f}"
                lines.append(
                    f"- [{item.category}, confidence {confidence}] {item.statement}"
                )
                if item.evidence:
                    lines.append(f"  - Evidence: {item.evidence}")
        else:
            lines.append("No observations were reported.")

        lines.extend(("", "## Guesses (not confirmed)", ""))
        if self.analysis.guesses:
            for item in self.analysis.guesses:
                confidence = "unknown" if item.confidence is None else f"{item.confidence:.2f}"
                lines.append(
                    f"- [{item.category}, confidence {confidence}] {item.statement}"
                )
                if item.rationale:
                    lines.append(f"  - Rationale: {item.rationale}")
        else:
            lines.append("No guesses were reported.")

        lines.extend(("", "## Problems detected", ""))
        if self.analysis.problems:
            for item in self.analysis.problems:
                confidence = "unknown" if item.confidence is None else f"{item.confidence:.2f}"
                lines.append(
                    f"- [{item.category}, severity {item.severity}, "
                    f"confidence {confidence}] {item.statement}"
                )
                if item.suggestion:
                    lines.append(f"  - Suggested fix: {item.suggestion}")
        else:
            lines.append("No problems were reported.")

        lines.extend(("", "## Suggested improvements", ""))
        if self.analysis.suggestions:
            lines.extend(f"- {item}" for item in self.analysis.suggestions)
        else:
            lines.append("No suggestions were reported.")

        if self.comparison is not None:
            lines.extend(("", "## Reference comparison", ""))
            lines.append(f"- Dimensions match: `{self.comparison.dimensions_match}`")
            lines.append(f"- Exact bytes match: `{self.comparison.exact_bytes_match}`")
            if self.comparison.estimated_similarity is None:
                lines.append("- Estimated visual similarity: not reported")
            else:
                lines.append(
                    "- Estimated visual similarity: "
                    f"`{self.comparison.estimated_similarity:.3f}` "
                    f"({self.comparison.similarity_basis})"
                )
            lines.append(f"- Objective pixel measurement: `{self.comparison.measured}`")
            lines.append(
                "- The similarity value is a model estimate, not a pixel-perfect "
                "or objective measurement."
            )
            for note in self.comparison.notes:
                lines.append(f"- Note: {note}")
            lines.extend(("", "### Differences", ""))
            if self.differences:
                for item in self.differences:
                    confidence = (
                        "unknown" if item.confidence is None else f"{item.confidence:.2f}"
                    )
                    lines.append(
                        f"- [{item.category}, severity {item.severity}, "
                        f"confidence {confidence}] {item.difference}"
                    )
                    if item.reference:
                        lines.append(f"  - Reference: {item.reference}")
                    if item.generated:
                        lines.append(f"  - Generated: {item.generated}")
                    if item.suggestion:
                        lines.append(f"  - Suggested fix: {item.suggestion}")
            else:
                lines.append("No differences were reported.")

        lines.extend(("", "## Images", ""))
        for item in self.images:
            lines.append(
                f"- `{item.path}` — {item.format} {item.width}x{item.height}, "
                f"{item.size_bytes} bytes, sha256 `{item.sha256}`, "
                f"role `{item.role}`, source `{item.source}`"
                + (
                    f", runtime run `{item.runtime_run_id}`"
                    if item.runtime_run_id
                    else ""
                )
            )

        lines.extend(
            (
                "",
                "## Limitations",
                "",
                "- Visual statements are model-generated observations, not ground truth.",
                "- Guesses are explicitly separated from observations.",
                "- Similarity is qualitative unless an independent measurement is recorded.",
                "- No pixel-perfect or objective similarity is claimed.",
                "- A report exists only after a vision provider returned usable output.",
            )
        )
        if self.warnings:
            lines.extend(("", "## Warnings", ""))
            lines.extend(f"- {item}" for item in self.warnings)
        return "\n".join(lines).rstrip() + "\n"
