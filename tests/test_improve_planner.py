"""Tests for project understanding and improvement planning."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from mcai.config import ImprovementSettings, KnowledgeSettings, Settings
from mcai.errors import ImprovementError
from mcai.improve.models import ExperimentRecord
from mcai.improve.planner import ImprovementPlanner
from mcai.improve.repository import ImprovementRepository
from mcai.knowledge.models import (
    KnowledgeDocument,
    Loader,
    SourceType,
    Verification,
)
from mcai.knowledge.store import KnowledgeStore
from mcai.project.detection import inspect_project

from improve_helpers import copy_project


def _settings(tmp_path, *, db=None, improve=None) -> Settings:
    return Settings(
        knowledge=KnowledgeSettings(database_path=db or tmp_path / "missing.db"),
        improve=improve or ImprovementSettings(),
    )


def test_plan_inspects_worldgen_features_and_risks(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    planner = ImprovementPlanner(project, _settings(tmp_path))

    plan = planner.plan("Make forests denser and improve tree shape")

    assert plan.loader == "forge"
    assert plan.minecraft_version == "1.20.1"
    assert plan.affected_files
    assert any("ExampleTreeFeature" in path for path in plan.affected_files)
    assert any(item.category == "trees" for item in plan.understanding.features)
    assert any(item.category == "biomes" for item in plan.understanding.features)
    assert plan.risks
    assert plan.verification_requirements
    assert any("API compatibility" in item for item in plan.risks)
    assert any("BUILD SUCCESSFUL" in item for item in plan.verification_requirements)
    assert any("Knowledge database not found" in item for item in plan.warnings)
    plan_file = project_path / ".mcai" / "improve" / "plans" / plan.plan_id / "plan.json"
    assert plan_file.is_file()
    stored = json.loads(plan_file.read_text(encoding="utf-8"))
    assert all(
        not item["content"] for item in stored["understanding"]["code_excerpts"]
    )


def test_hydrate_reloads_persisted_excerpts(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    planner = ImprovementPlanner(project, _settings(tmp_path))
    plan = planner.plan("Make forests denser and improve tree shape")
    loaded = planner.repository.load_plan(plan.plan_id)
    assert loaded.understanding.code_excerpts
    assert all(not item.content for item in loaded.understanding.code_excerpts)

    hydrated = planner.hydrate(loaded)

    assert any(item.content for item in hydrated.understanding.code_excerpts)
    assert any(
        "return false;" in item.content
        for item in hydrated.understanding.code_excerpts
    )


def test_plan_uses_cited_research(tmp_path):
    project_path = copy_project(tmp_path)
    db = tmp_path / "knowledge.db"
    store = KnowledgeStore(db)
    document = KnowledgeDocument(
        url="https://docs.minecraftforge.net/en/1.20.1/worldgen/biome",
        title="Forge 1.20.1 biome and feature documentation",
        content=(
            "Forge 1.20.1 world generation uses biomes, configured features, "
            "placed features, and tree configuration. Verify every API against "
            "the exact Minecraft version before editing source."
        ),
        source_type=SourceType.OFFICIAL_DOCS,
        publisher="MinecraftForge",
        minecraft_version="1.20.1",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        retrieved_at=datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc),
    )
    store.ingest(document, [document.content])
    store.close()

    planner = ImprovementPlanner(
        inspect_project(project_path),
        _settings(tmp_path, db=db),
    )
    plan = planner.plan("Add denser trees to the example biome")

    assert plan.research is not None
    assert plan.research.citations
    assert plan.research.citations[0]["url"].startswith("https://docs.minecraftforge.net")
    assert "1.20.1" in plan.research.query


def test_plan_includes_similar_experiment_memory(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    settings = _settings(tmp_path)
    repository = ImprovementRepository(
        project_path,
        settings.improve.experiment_root,
    )
    repository.save_experiment(
        ExperimentRecord(
            experiment_id="experiment-old",
            created_at="2026-12-01T00:00:00Z",
            updated_at="2026-12-01T00:00:00Z",
            goal="Make forests denser with more trees",
            project_name=project.name,
            project_root=str(project.root),
            loader=project.loader.value,
            minecraft_version=project.minecraft_version,
            loader_version=project.loader_version,
            status="completed",
            outcome="build_succeeded",
            successful_approaches=("A tree placement change compiled.",),
        )
    )
    planner = ImprovementPlanner(project, settings, repository=repository)

    plan = planner.plan("Make forests denser with more trees")

    assert plan.prior_experiments
    assert plan.prior_experiments[0]["experiment_id"] == "experiment-old"


def test_plan_rejects_empty_goal(tmp_path):
    project = inspect_project(copy_project(tmp_path))
    planner = ImprovementPlanner(project, _settings(tmp_path))
    with pytest.raises(ImprovementError, match="goal"):
        planner.plan("   ")
