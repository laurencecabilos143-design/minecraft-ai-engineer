"""Project-aware improvement planning using code structure and cited research."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from mcai.config import Settings
from mcai.errors import ImprovementError, KnowledgeError
from mcai.knowledge.cli import build_research_service
from mcai.knowledge.store import KnowledgeStore
from mcai.project.editing import ProjectEditor
from mcai.project.index import build_index, search_index
from mcai.project.models import JavaType, ProjectIndex, ProjectInfo

from .models import (
    CodeExcerpt,
    FeatureSummary,
    ImprovementPlan,
    ProjectUnderstanding,
    ResearchSummary,
)
from .repository import ImprovementRepository

_CATEGORY_ORDER = ("biomes", "worldgen", "trees", "registration", "mod_init", "events")
_CATEGORY_HINTS = {
    "biome": "biomes",
    "biomes": "biomes",
    "tree": "trees",
    "trees": "trees",
    "forest": "trees",
    "forests": "trees",
    "vegetation": "trees",
    "feature": "worldgen",
    "features": "worldgen",
    "terrain": "worldgen",
    "world": "worldgen",
    "worldgen": "worldgen",
    "mountain": "worldgen",
    "mountains": "worldgen",
    "river": "worldgen",
    "rivers": "worldgen",
    "water": "worldgen",
    "block": "blocks_items",
    "blocks": "blocks_items",
    "item": "blocks_items",
    "items": "blocks_items",
}
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
        "into", "is", "it", "make", "more", "of", "on", "or", "the", "to",
        "with", "add", "create", "change", "improve", "should", "would",
        "could", "please", "custom", "existing",
    }
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _terms(text: str) -> set[str]:
    return {
        item
        for item in re.split(r"[^a-z0-9_]+", text.casefold())
        if len(item) >= 3 and item not in _STOPWORDS
    }


class ImprovementPlanner:
    """Inspect a project and produce a structured, version-aware plan."""

    def __init__(
        self,
        project: ProjectInfo,
        settings: Settings,
        *,
        repository: ImprovementRepository | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.project = project
        self.settings = settings
        self.env = os.environ if env is None else env
        self.editor = ProjectEditor(project.root)
        self.repository = repository or ImprovementRepository(
            project.root,
            settings.improve.experiment_root,
            env=self.env,
        )

    def plan(self, goal: str, *, research: bool = True) -> ImprovementPlan:
        text = " ".join((goal or "").split())
        if not text:
            raise ImprovementError("improvement goal must not be empty")
        index = build_index(self.project)
        understanding = self._understand(index)
        affected = self._affected_files(index, text)
        research_summary, research_warnings = (
            self._research(text) if research else (None, ())
        )
        prior = self.repository.find_similar(
            text,
            loader=self.project.loader.value,
            minecraft_version=self.project.minecraft_version,
            limit=self.settings.improve.history_limit,
        )
        warnings = tuple(
            dict.fromkeys(
                (
                    *understanding.warnings,
                    *research_warnings,
                    *(() if affected else ("No focused source files matched the goal.",)),
                )
            )
        )
        plan = ImprovementPlan(
            plan_id=self.repository.new_id("plan"),
            created_at=_now(),
            goal=text,
            project_name=self.project.name,
            project_root=str(self.project.root),
            loader=self.project.loader.value,
            minecraft_version=self.project.minecraft_version,
            loader_version=self.project.loader_version,
            understanding=understanding,
            research=research_summary,
            prior_experiments=tuple(
                {
                    "experiment_id": item.experiment_id,
                    "goal": item.goal,
                    "outcome": item.outcome,
                    "status": item.status,
                    "created_at": item.created_at,
                }
                for item in prior
            ),
            steps=(
                "Inspect the project structure, loader, Minecraft version, and existing world-generation code.",
                "Research the relevant APIs using the configured knowledge base and cite the sources.",
                "Produce a focused source proposal and review its complete diff before writing.",
                "Apply only after explicit approval, using project backups and rollback support.",
                "Build the project with the existing safe Gradle workflow.",
                "If the build fails, use compiler/Gradle diagnostics and cited research to propose a correction, within the configured iteration limit.",
                "If a runtime run and screenshots are supplied, evaluate the visuals and separate measurements from estimates.",
                "Save the goal, changes, build results, runtime evidence, and lessons to experiment memory.",
            ),
            affected_files=affected,
            expected_outcomes=(
                "A reviewed, path-confined source change that addresses the stated goal.",
                "A real Gradle result; success is reported only when Gradle confirms BUILD SUCCESSFUL.",
                "A visual evaluation only when real screenshots exist, with measured facts separated from model estimates.",
                "A persistent experiment record that future plans can consult.",
            ),
            risks=(
                "Minecraft, Forge, and NeoForge APIs are version-specific; no API compatibility is assumed.",
                "World-generation changes can affect biome placement, tree density, terrain shape, and performance.",
                "A build or runtime may be unavailable; missing dependencies stop the loop instead of being reported as success.",
                "Visual analysis is model-generated unless an independent measurement is recorded.",
            ),
            verification_requirements=(
                "The project must compile through the existing Gradle build workflow.",
                "Gradle must print BUILD SUCCESSFUL before a build is considered successful.",
                "Any visual claim must come from real runtime screenshots and a vision report.",
                "Reference comparisons must state whether similarity is measured or estimated.",
                "The user must approve source writes, and backups must remain available for rollback.",
            ),
            warnings=warnings,
        )
        self.repository.save_plan(plan)
        return plan

    def hydrate(self, plan: ImprovementPlan) -> ImprovementPlan:
        """Reload persisted excerpts from current source before proposal generation."""
        excerpts = plan.understanding.code_excerpts
        if not excerpts or any(item.content for item in excerpts):
            return plan
        remaining = self.settings.improve.max_context_chars
        hydrated: list[CodeExcerpt] = []
        for excerpt in excerpts:
            if remaining <= 0:
                break
            try:
                content = self.editor.read(excerpt.path)
            except Exception:
                continue
            encoded = content.encode("utf-8")
            clipped = encoded[:remaining].decode("utf-8", errors="replace")
            hydrated.append(
                CodeExcerpt(
                    path=excerpt.path,
                    content=clipped,
                    truncated=len(encoded) > remaining,
                    sha256=hashlib.sha256(encoded).hexdigest(),
                )
            )
            remaining -= len(clipped)
        return replace(
            plan,
            understanding=replace(
                plan.understanding,
                code_excerpts=tuple(hydrated),
            ),
        )

    def _understand(self, index: ProjectIndex) -> ProjectUnderstanding:
        features: list[FeatureSummary] = []
        for category in _CATEGORY_ORDER:
            for item in index.types:
                categories = tuple(
                    dict.fromkeys((*_file_categories(index, item), *item.categories))
                )
                if category not in categories:
                    continue
                features.append(_feature(category, item))
                if len(features) >= self.settings.improve.max_affected_files:
                    break
            if len(features) >= self.settings.improve.max_affected_files:
                break

        resources = self._resource_files()
        excerpts: list[CodeExcerpt] = []
        remaining = self.settings.improve.max_context_chars
        context_goal = " ".join(feature.category for feature in features)
        for path in self._affected_files(index, context_goal)[
            : self.settings.improve.max_affected_files
        ]:
            if remaining <= 0:
                break
            try:
                content = self.editor.read(path)
            except Exception:
                continue
            encoded = content.encode("utf-8")
            clipped = encoded[:remaining].decode("utf-8", errors="replace")
            excerpts.append(
                CodeExcerpt(
                    path=path,
                    content=clipped,
                    truncated=len(encoded) > remaining,
                    sha256=hashlib.sha256(encoded).hexdigest(),
                )
            )
            remaining -= len(clipped)

        warnings = list(self.project.warnings)
        if not index.types:
            warnings.append("No Java types were indexed; source changes cannot be planned yet.")
        warnings.append(
            "API compatibility is not assumed across Minecraft, Forge, or NeoForge versions."
        )
        return ProjectUnderstanding(
            project_name=self.project.name,
            project_root=str(self.project.root),
            loader=self.project.loader.value,
            minecraft_version=self.project.minecraft_version,
            loader_version=self.project.loader_version,
            source_roots=self.project.source_roots,
            dependencies=tuple(item.coordinate for item in self.project.dependencies),
            mod_ids=tuple(item.mod_id for item in self.project.mod_metadata),
            features=tuple(features),
            resource_files=resources,
            code_excerpts=tuple(excerpts),
            warnings=tuple(dict.fromkeys(warnings)),
        )

    def _affected_files(self, index: ProjectIndex, goal: str) -> tuple[str, ...]:
        tokens = sorted(_terms(goal))
        scores: dict[str, int] = {}
        for token in tokens:
            try:
                hits = search_index(index, token, kind="type", limit=10)
            except Exception:
                continue
            for hit in hits:
                scores[hit.file] = scores.get(hit.file, 0) + hit.score
        categories = {
            _CATEGORY_HINTS[token] for token in tokens if token in _CATEGORY_HINTS
        }
        for category in categories:
            for item in index.types:
                if category in item.categories or category in _file_categories(index, item):
                    scores[item.file] = scores.get(item.file, 0) + 1
        if not scores:
            for category in ("biomes", "worldgen", "trees"):
                for item in index.types:
                    if category in item.categories or category in _file_categories(index, item):
                        scores[item.file] = scores.get(item.file, 0) + 1
        ranked = sorted(scores, key=lambda path: (-scores[path], path))
        return tuple(ranked[: self.settings.improve.max_affected_files])

    def _resource_files(self) -> tuple[str, ...]:
        root = self.project.root / "src" / "main" / "resources"
        if not root.is_dir():
            return ()
        found: list[str] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if not resolved.is_relative_to(self.project.root):
                continue
            relative = resolved.relative_to(self.project.root).as_posix()
            lowered = relative.casefold()
            if not any(
                token in lowered
                for token in (
                    "worldgen", "biome", "feature", "tree", "dimension",
                    "configured", "placed", "terrain", "mods.toml",
                )
            ):
                continue
            found.append(relative)
            if len(found) >= self.settings.improve.max_affected_files:
                break
        return tuple(found)

    def _research(self, goal: str) -> tuple[ResearchSummary | None, tuple[str, ...]]:
        db_path = Path(self.settings.knowledge.database_path)
        if not db_path.is_file():
            return None, (
                "Knowledge database not found; the plan has no cited research. "
                "Run `mcai knowledge bootstrap` or pass a configured database.",
            )
        version = (
            self.project.minecraft_version
            if self.project.minecraft_version != "unknown"
            else "general"
        )
        loader = self.project.loader.value or "general"
        query = f"{goal} Minecraft {version} {loader} world generation"
        store = None
        try:
            store = KnowledgeStore(db_path)
            service = build_research_service(store, self.settings)
            answer = service.research(
                query,
                minecraft_version=version,
                loader=loader,
                limit=self.settings.improve.research_limit,
                hybrid=True,
            )
        except (KnowledgeError, ValueError, OSError) as exc:
            return None, (f"Research lookup failed: {exc}",)
        except Exception as exc:
            return None, (f"Research lookup failed: {exc}",)
        finally:
            if store is not None:
                store.close()
        return (
            ResearchSummary(
                query=query,
                answer=answer.answer,
                citations=tuple(citation.to_dict() for citation in answer.citations),
                warnings=tuple(answer.warnings),
                coverage=answer.coverage,
                missing_concepts=tuple(answer.missing_concepts),
            ),
            tuple(answer.warnings),
        )


def _file_categories(index: ProjectIndex, item: JavaType) -> tuple[str, ...]:
    for file in index.files:
        if file.path == item.file:
            return file.categories
    return ()


def _feature(category: str, item: JavaType) -> FeatureSummary:
    detail = item.kind
    if item.extends:
        detail += " extends " + ", ".join(item.extends)
    if item.implements:
        detail += " implements " + ", ".join(item.implements)
    return FeatureSummary(
        category=category,
        name=item.qualified_name,
        kind=item.kind,
        file=item.file,
        line=item.line,
        detail=detail,
    )
