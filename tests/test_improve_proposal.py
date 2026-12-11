"""Tests for proposal review, approval, application, and rollback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcai.config import Settings
from mcai.errors import ImprovementError, ImprovementUnavailable, ProjectError
from mcai.improve.models import FileChange, ImprovementProposal
from mcai.improve.planner import ImprovementPlanner
from mcai.improve.proposal import (
    ImprovementProposalGenerator,
    apply_proposal,
    review_proposal,
)
from mcai.project.detection import inspect_project
from mcai.project.editing import ProjectEditor

from improve_helpers import FakeLLM, copy_project


TREE = "src/main/java/com/example/forge/worldgen/ExampleTreeFeature.java"
BIOME = "src/main/java/com/example/forge/worldgen/ExampleBiome.java"


def _plan(project, tmp_path):
    return ImprovementPlanner(project, Settings()).plan("Improve tree generation", research=False)


def _proposal(plan, path, content, *, create=False):
    return ImprovementProposal(
        proposal_id="proposal-test",
        plan_id=plan.plan_id,
        created_at="2026-12-11T00:00:00Z",
        summary="Test proposal",
        changes=(
            FileChange(
                path=path,
                content=content,
                create=create,
                rationale="Focused test change.",
            ),
        ),
    )


def test_review_does_not_write_and_attaches_diff(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    proposal = _proposal(plan, TREE, original.replace("return false;", "return true;"))

    reviewed = review_proposal(
        plan,
        proposal,
        project=project,
        editor=editor,
        settings=Settings(),
    )

    assert reviewed.reviewed is True
    assert reviewed.changes[0].changed is True
    assert reviewed.changes[0].diff
    assert reviewed.changes[0].base_sha256
    assert editor.read(TREE) == original


def test_apply_requires_explicit_approval(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    reviewed = review_proposal(
        plan,
        _proposal(plan, TREE, original.replace("return false;", "return true;")),
        project=project,
        editor=editor,
        settings=Settings(),
    )

    with pytest.raises(ImprovementError, match="approval"):
        apply_proposal(reviewed, project=project, editor=editor)
    assert editor.read(TREE) == original


def test_apply_and_editor_rollback(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    reviewed = review_proposal(
        plan,
        _proposal(plan, TREE, original.replace("return false;", "return true;")),
        project=project,
        editor=editor,
        settings=Settings(),
    )

    edits = apply_proposal(reviewed, project=project, editor=editor, approve=True)

    assert "return true" in editor.read(TREE)
    assert edits[0].backup is not None
    editor.rollback(edits[0].backup, approve=True)
    assert editor.read(TREE) == original


def test_apply_refuses_when_source_changed_after_review(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    reviewed = review_proposal(
        plan,
        _proposal(plan, TREE, original.replace("return false;", "return true;")),
        project=project,
        editor=editor,
        settings=Settings(),
    )
    editor.apply(TREE, original + "\n// user edit\n", approve=True)

    with pytest.raises(ImprovementError, match="source changed"):
        apply_proposal(reviewed, project=project, editor=editor, approve=True)
    assert "user edit" in editor.read(TREE)


def test_review_rejects_unrelated_path(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    with pytest.raises(ImprovementError, match="allowed Java/resource scope"):
        review_proposal(
            plan,
            _proposal(plan, "README.md", "changed\n"),
            project=project,
            editor=editor,
            settings=Settings(),
        )


def test_review_rejects_duplicate_paths(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    proposal = ImprovementProposal(
        proposal_id="proposal-test",
        plan_id=plan.plan_id,
        created_at="2026-12-11T00:00:00Z",
        summary="duplicate",
        changes=(
            FileChange(path=TREE, content=original + "\n// one\n"),
            FileChange(path=TREE, content=original + "\n// two\n"),
        ),
    )
    with pytest.raises(ImprovementError, match="same file twice"):
        review_proposal(
            plan,
            proposal,
            project=project,
            editor=editor,
            settings=Settings(),
        )


def test_apply_revalidates_scope_for_tampered_reviewed_proposal(tmp_path):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    original = editor.read(TREE)
    reviewed = review_proposal(
        plan,
        _proposal(plan, TREE, original.replace("return false;", "return true;")),
        project=project,
        editor=editor,
        settings=Settings(),
    )
    tampered = ImprovementProposal.from_dict(reviewed.to_dict())
    tampered = ImprovementProposal(
        proposal_id=tampered.proposal_id,
        plan_id=tampered.plan_id,
        created_at=tampered.created_at,
        summary=tampered.summary,
        changes=(
            FileChange(
                path="README.md",
                content="tampered",
            ),
        ),
        reviewed=True,
        reviewed_at=tampered.reviewed_at,
    )

    with pytest.raises(ImprovementError, match="allowed Java/resource scope"):
        apply_proposal(tampered, project=project, editor=editor, approve=True)
    assert editor.read(TREE) == original


def test_apply_transaction_rolls_back_on_write_failure(tmp_path, monkeypatch):
    project_path = copy_project(tmp_path)
    project = inspect_project(project_path)
    editor = ProjectEditor(project_path)
    plan = _plan(project, tmp_path)
    tree_original = editor.read(TREE)
    biome_original = editor.read(BIOME)
    proposal = ImprovementProposal(
        proposal_id="proposal-test",
        plan_id=plan.plan_id,
        created_at="2026-12-11T00:00:00Z",
        summary="two files",
        changes=(
            FileChange(path=TREE, content=tree_original + "\n// tree\n"),
            FileChange(path=BIOME, content=biome_original + "\n// biome\n"),
        ),
    )
    reviewed = review_proposal(
        plan,
        proposal,
        project=project,
        editor=editor,
        settings=Settings(),
    )
    original_apply = editor.apply

    def failing_apply(path, content, *, create=False, approve=False):
        if str(path) == BIOME:
            raise ProjectError("simulated write failure")
        return original_apply(path, content, create=create, approve=approve)

    monkeypatch.setattr(editor, "apply", failing_apply)
    with pytest.raises(ImprovementError, match="rolled back"):
        apply_proposal(reviewed, project=project, editor=editor, approve=True)

    assert editor.read(TREE) == tree_original
    assert editor.read(BIOME) == biome_original


def test_generator_requires_provider(tmp_path):
    generator = ImprovementProposalGenerator(Settings())
    assert generator.available is False
    project = inspect_project(copy_project(tmp_path))
    plan = ImprovementPlanner(project, Settings()).plan("tree", research=False)
    with pytest.raises(ImprovementUnavailable, match="LLM provider"):
        generator.generate(plan)


def test_generator_parses_fenced_json(tmp_path):
    project = inspect_project(copy_project(tmp_path))
    plan = _plan(project, tmp_path)
    content = (project.root / TREE).read_text(encoding="utf-8").replace(
        "return false;", "return true;"
    )
    response = json.dumps(
        {
            "summary": "fenced",
            "changes": [
                {
                    "path": TREE,
                    "content": content,
                    "create": False,
                    "rationale": "test",
                }
            ],
        }
    )
    llm = FakeLLM([f"```json\n{response}\n```"])
    generator = ImprovementProposalGenerator(Settings(), llm=llm)

    proposal = generator.generate(plan)

    assert proposal.provider == "fake"
    assert proposal.changes[0].path == TREE
