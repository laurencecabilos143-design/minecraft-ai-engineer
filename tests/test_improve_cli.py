"""CLI tests for bounded improvement commands."""

from __future__ import annotations

import json
from pathlib import Path

from mcai.cli import main

from improve_helpers import copy_project


TREE = "src/main/java/com/example/forge/worldgen/ExampleTreeFeature.java"


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _write_proposal(project_path: Path, plan_id: str, content: str) -> Path:
    proposal = {
        "plan_id": plan_id,
        "summary": "CLI test proposal",
        "changes": [
            {
                "path": TREE,
                "content": content,
                "create": False,
                "rationale": "CLI test.",
            }
        ],
    }
    path = project_path.parent / "proposal.json"
    path.write_text(json.dumps(proposal), encoding="utf-8")
    return path


def test_improve_plan_json(tmp_path, capsys):
    project = copy_project(tmp_path)
    code = main(
        [
            "improve",
            "plan",
            "--project",
            str(project),
            "--goal",
            "Make forests denser",
            "--no-research",
            "--json",
        ]
    )
    assert code == 0
    data = _json(capsys)
    assert data["loader"] == "forge"
    assert data["minecraft_version"] == "1.20.1"
    assert data["affected_files"]
    assert all(
        not item["content"] for item in data["understanding"]["code_excerpts"]
    )


def test_improve_review_apply_history_rollback(tmp_path, capsys):
    project = copy_project(tmp_path)
    original = (project / TREE).read_text(encoding="utf-8")
    changed = original.replace("return false;", "return true;")

    assert (
        main(
            [
                "improve",
                "plan",
                "--project",
                str(project),
                "--goal",
                "Make the tree feature return true",
                "--no-research",
                "--json",
            ]
        )
        == 0
    )
    plan = _json(capsys)
    proposal_path = _write_proposal(project, plan["plan_id"], changed)

    assert (
        main(
            [
                "improve",
                "review",
                "--project",
                str(project),
                "--plan",
                plan["plan_id"],
                "--proposal",
                str(proposal_path),
                "--json",
            ]
        )
        == 0
    )
    reviewed = _json(capsys)
    reviewed_path = project.parent / "reviewed.json"
    reviewed_path.write_text(json.dumps(reviewed), encoding="utf-8")
    assert reviewed["reviewed"] is True
    assert (project / TREE).read_text(encoding="utf-8") == original

    assert (
        main(
            [
                "improve",
                "apply",
                "--project",
                str(project),
                "--proposal",
                str(reviewed_path),
            ]
        )
        == 2
    )
    assert "--approve" in capsys.readouterr().err
    assert (project / TREE).read_text(encoding="utf-8") == original

    assert (
        main(
            [
                "improve",
                "apply",
                "--project",
                str(project),
                "--proposal",
                str(reviewed_path),
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    applied = _json(capsys)
    experiment_id = applied["experiment"]["experiment_id"]
    assert "return true" in (project / TREE).read_text(encoding="utf-8")

    assert main(["improve", "history", "--project", str(project), "--json"]) == 0
    history = _json(capsys)
    assert history[0]["experiment_id"] == experiment_id
    assert history[0]["outcome"] == "applied"

    assert (
        main(
            [
                "improve",
                "rollback",
                "--project",
                str(project),
                "--run",
                experiment_id,
            ]
        )
        == 2
    )
    assert "--approve" in capsys.readouterr().err
    assert "return true" in (project / TREE).read_text(encoding="utf-8")

    assert (
        main(
            [
                "improve",
                "rollback",
                "--project",
                str(project),
                "--run",
                experiment_id,
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    rolled = _json(capsys)
    assert rolled["status"] == "rolled_back"
    assert (project / TREE).read_text(encoding="utf-8") == original


def test_improve_run_without_llm_is_blocked_and_status_is_saved(tmp_path, capsys):
    project = copy_project(tmp_path)
    assert (
        main(
            [
                "improve",
                "run",
                "--project",
                str(project),
                "--goal",
                "Make forests denser",
                "--no-research",
                "--json",
            ]
        )
        == 1
    )
    run = _json(capsys)
    assert run["status"] == "blocked"
    assert run["outcome"] == "dependency_unavailable"
    assert run["approval_required"] is False

    assert main(["improve", "status", "--project", str(project), "--json"]) == 0
    status = _json(capsys)
    assert status["run_id"] == run["run_id"]
    assert status["status"] == "blocked"


def test_improve_status_without_runs_is_an_error(tmp_path, capsys):
    project = copy_project(tmp_path)
    assert main(["improve", "status", "--project", str(project), "--json"]) == 2
    assert "no improvement runs" in capsys.readouterr().err
