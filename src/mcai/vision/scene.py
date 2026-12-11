"""Minecraft scene-understanding schema, prompts, and response parsing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from mcai.errors import VisionProviderError

SCENE_CATEGORIES = frozenset(
    {
        "trees",
        "vegetation",
        "forest_density",
        "tree_silhouettes",
        "mountains",
        "cliffs",
        "water",
        "shorelines",
        "terrain",
        "lighting",
        "atmosphere",
        "other",
    }
)
_SEVERITIES = frozenset({"low", "medium", "high", "unknown"})
_CATEGORY_ALIASES = {
    "tree": "trees",
    "forest": "forest_density",
    "forest_density_and_distribution": "forest_density",
    "tree_shape": "tree_silhouettes",
    "tree_shapes": "tree_silhouettes",
    "silhouettes": "tree_silhouettes",
    "mountain": "mountains",
    "elevation": "mountains",
    "rocky_cliffs": "cliffs",
    "exposed_stone": "cliffs",
    "rivers": "water",
    "streams": "water",
    "waterfalls": "water",
    "shore": "shorelines",
    "shoreline": "shorelines",
    "terrain_composition": "terrain",
    "light": "lighting",
    "weather": "atmosphere",
}
PROMPT_VERSION = "phase5-v1"
_MAX_ITEMS = 100
_MAX_TEXT = 2000


@dataclass(frozen=True)
class SceneObservation:
    category: str
    statement: str
    confidence: float | None = None
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "statement": self.statement,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneObservation":
        return cls(
            category=str(data.get("category", "other")),
            statement=str(data.get("statement", "")),
            confidence=_optional_float(data.get("confidence")),
            evidence=str(data.get("evidence", "")),
        )


@dataclass(frozen=True)
class VisualGuess:
    category: str
    statement: str
    confidence: float | None = None
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "statement": self.statement,
            "confidence": self.confidence,
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisualGuess":
        return cls(
            category=str(data.get("category", "other")),
            statement=str(data.get("statement", "")),
            confidence=_optional_float(data.get("confidence")),
            rationale=str(data.get("rationale", "")),
        )


@dataclass(frozen=True)
class VisualProblem:
    category: str
    statement: str
    severity: str = "unknown"
    confidence: float | None = None
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "statement": self.statement,
            "severity": self.severity,
            "confidence": self.confidence,
            "suggestion": self.suggestion,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisualProblem":
        return cls(
            category=str(data.get("category", "other")),
            statement=str(data.get("statement", "")),
            severity=str(data.get("severity", "unknown")),
            confidence=_optional_float(data.get("confidence")),
            suggestion=str(data.get("suggestion", "")),
        )


@dataclass(frozen=True)
class VisualDifference:
    category: str
    reference: str
    generated: str
    difference: str
    severity: str = "unknown"
    confidence: float | None = None
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "reference": self.reference,
            "generated": self.generated,
            "difference": self.difference,
            "severity": self.severity,
            "confidence": self.confidence,
            "suggestion": self.suggestion,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VisualDifference":
        return cls(
            category=str(data.get("category", "other")),
            reference=str(data.get("reference", "")),
            generated=str(data.get("generated", "")),
            difference=str(data.get("difference", "")),
            severity=str(data.get("severity", "unknown")),
            confidence=_optional_float(data.get("confidence")),
            suggestion=str(data.get("suggestion", "")),
        )


@dataclass(frozen=True)
class SceneAnalysis:
    summary: str
    observations: tuple[SceneObservation, ...] = ()
    guesses: tuple[VisualGuess, ...] = ()
    problems: tuple[VisualProblem, ...] = ()
    suggestions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "observations": [item.to_dict() for item in self.observations],
            "guesses": [item.to_dict() for item in self.guesses],
            "problems": [item.to_dict() for item in self.problems],
            "suggestions": list(self.suggestions),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneAnalysis":
        return cls(
            summary=str(data.get("summary", "")),
            observations=tuple(
                SceneObservation.from_dict(item)
                for item in data.get("observations", [])
                if isinstance(item, dict)
            ),
            guesses=tuple(
                VisualGuess.from_dict(item)
                for item in data.get("guesses", [])
                if isinstance(item, dict)
            ),
            problems=tuple(
                VisualProblem.from_dict(item)
                for item in data.get("problems", [])
                if isinstance(item, dict)
            ),
            suggestions=tuple(str(item) for item in data.get("suggestions", [])),
        )


@dataclass(frozen=True)
class ComparisonPayload:
    analysis: SceneAnalysis
    differences: tuple[VisualDifference, ...]
    estimated_similarity: float | None


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VisionProviderError("vision confidence/similarity must be a number")
    number = float(value)
    if not 0.0 <= number <= 1.0:
        raise VisionProviderError("vision confidence/similarity must be between 0 and 1")
    return number


def _text(value: Any, field_name: str, *, required: bool = False) -> str:
    if value is None:
        if required:
            raise VisionProviderError(f"vision response is missing {field_name}")
        return ""
    if not isinstance(value, str):
        raise VisionProviderError(f"vision response {field_name} must be text")
    text = " ".join(value.split()).strip()
    if required and not text:
        raise VisionProviderError(f"vision response {field_name} must not be empty")
    return text[:_MAX_TEXT]


def _category(value: Any) -> tuple[str, str | None]:
    raw = str(value or "other").strip().lower().replace("-", "_").replace(" ", "_")
    category = _CATEGORY_ALIASES.get(raw, raw)
    if category in SCENE_CATEGORIES:
        return category, None
    return "other", f"unknown scene category {raw!r} mapped to 'other'"


def _severity(value: Any) -> str:
    severity = str(value or "unknown").strip().lower()
    return severity if severity in _SEVERITIES else "unknown"


def _list(value: Any, name: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise VisionProviderError(f"vision response {name} must be a list")
    return value[:_MAX_ITEMS]


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract one JSON object from plain or fenced model output."""
    if not isinstance(text, str) or not text.strip():
        raise VisionProviderError("vision provider returned empty output")
    candidate = text.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        candidate = "\n".join(lines).strip()
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start < 0 or end <= start:
        raise VisionProviderError("vision provider did not return a JSON object")
    try:
        payload = json.loads(candidate[start:end + 1])
    except (TypeError, ValueError) as exc:
        raise VisionProviderError("vision provider returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise VisionProviderError("vision provider JSON must be an object")
    return payload


def parse_scene_payload(payload: dict[str, Any]) -> tuple[SceneAnalysis, tuple[str, ...]]:
    if not isinstance(payload, dict):
        raise VisionProviderError("vision response must be a JSON object")
    warnings: list[str] = []

    def category_for(value: Any) -> str:
        category, warning = _category(value)
        if warning:
            warnings.append(warning)
        return category

    observations = []
    for item in _list(payload.get("observations"), "observations"):
        if not isinstance(item, dict):
            raise VisionProviderError("each observation must be an object")
        observations.append(
            SceneObservation(
                category=category_for(item.get("category")),
                statement=_text(item.get("statement"), "observation statement", required=True),
                confidence=_optional_float(item.get("confidence")),
                evidence=_text(item.get("evidence"), "observation evidence"),
            )
        )

    guesses = []
    for item in _list(payload.get("guesses"), "guesses"):
        if not isinstance(item, dict):
            raise VisionProviderError("each guess must be an object")
        guesses.append(
            VisualGuess(
                category=category_for(item.get("category")),
                statement=_text(item.get("statement"), "guess statement", required=True),
                confidence=_optional_float(item.get("confidence")),
                rationale=_text(item.get("rationale"), "guess rationale"),
            )
        )

    problems = []
    for item in _list(payload.get("problems"), "problems"):
        if not isinstance(item, dict):
            raise VisionProviderError("each problem must be an object")
        problems.append(
            VisualProblem(
                category=category_for(item.get("category")),
                statement=_text(item.get("statement"), "problem statement", required=True),
                severity=_severity(item.get("severity")),
                confidence=_optional_float(item.get("confidence")),
                suggestion=_text(item.get("suggestion"), "problem suggestion"),
            )
        )

    suggestions = []
    for item in _list(payload.get("suggestions"), "suggestions"):
        suggestions.append(_text(item, "suggestion", required=True))

    analysis = SceneAnalysis(
        summary=_text(payload.get("summary"), "summary"),
        observations=tuple(observations),
        guesses=tuple(guesses),
        problems=tuple(problems),
        suggestions=tuple(suggestions),
    )
    return analysis, tuple(dict.fromkeys(warnings))


def parse_comparison_payload(payload: dict[str, Any]) -> tuple[ComparisonPayload, tuple[str, ...]]:
    analysis, warnings = parse_scene_payload(payload)
    warnings = list(warnings)
    differences = []
    for item in _list(payload.get("differences"), "differences"):
        if not isinstance(item, dict):
            raise VisionProviderError("each difference must be an object")
        category, warning = _category(item.get("category"))
        if warning:
            warnings.append(warning)
        differences.append(
            VisualDifference(
                category=category,
                reference=_text(item.get("reference"), "difference reference"),
                generated=_text(item.get("generated"), "difference generated"),
                difference=_text(
                    item.get("difference"), "difference description", required=True
                ),
                severity=_severity(item.get("severity")),
                confidence=_optional_float(item.get("confidence")),
                suggestion=_text(item.get("suggestion"), "difference suggestion"),
            )
        )
    similarity = _optional_float(payload.get("estimated_similarity"))
    return (
        ComparisonPayload(
            analysis=analysis,
            differences=tuple(differences),
            estimated_similarity=similarity,
        ),
        tuple(dict.fromkeys(warnings)),
    )


def _schema_text(comparison: bool) -> str:
    lines = [
        "Return ONLY a JSON object. Do not wrap it in prose.",
        "Allowed categories: " + ", ".join(sorted(SCENE_CATEGORIES)) + ".",
        "Use confidence values from 0.0 to 1.0.",
        "Put directly visible claims in observations. Put uncertain interpretations in guesses.",
        "Put concrete visual defects in problems and practical fixes in suggestions.",
        'Shape: {"summary": "...", "observations": [{"category": "...", '
        '"statement": "...", "confidence": 0.0, "evidence": "..."}], '
        '"guesses": [{"category": "...", "statement": "...", "confidence": 0.0, '
        '"rationale": "..."}], "problems": [{"category": "...", "statement": "...", '
        '"severity": "low|medium|high", "confidence": 0.0, "suggestion": "..."}], '
        '"suggestions": ["..."]}',
    ]
    if comparison:
        lines.extend(
            [
                "You are comparing a REFERENCE image with a GENERATED image.",
                "The first image is the reference; the second is generated.",
                "Add a differences list. Each item must describe reference, generated, "
                "the difference, severity, confidence, and a suggestion.",
                "Add estimated_similarity from 0.0 to 1.0. This is a qualitative "
                "model estimate, NOT a pixel metric or an objective measurement.",
                "Never claim pixel-perfect matching or objective similarity.",
                'Add: "differences": [{"category": "...", "reference": "...", '
                '"generated": "...", "difference": "...", "severity": "...", '
                '"confidence": 0.0, "suggestion": "..."}], '
                '"estimated_similarity": 0.0',
            ]
        )
    return "\n".join(lines)


def build_scene_prompt(user_prompt: str = "") -> str:
    prompt = (
        "You are inspecting Minecraft Java screenshots for terrain-generation and "
        "vegetation evidence. Analyze trees and vegetation, forest density and "
        "distribution, tree silhouettes and shapes, mountains and elevation appearance, "
        "rocky cliffs and exposed stone, rivers/streams/waterfalls, shorelines and "
        "transitions, terrain composition, lighting, and atmosphere.\n"
        + _schema_text(comparison=False)
    )
    if user_prompt.strip():
        prompt += "\nAdditional operator instruction: " + user_prompt.strip()
    return prompt


def build_comparison_prompt(user_prompt: str = "") -> str:
    prompt = (
        "You are comparing Minecraft Java screenshots. Compare tree shape and placement, "
        "forest density, terrain structure, mountain silhouettes, water placement, and "
        "qualitative visual similarity.\n"
        + _schema_text(comparison=True)
    )
    if user_prompt.strip():
        prompt += "\nAdditional operator instruction: " + user_prompt.strip()
    return prompt
