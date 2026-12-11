"""CLI tests for project inspection, code navigation, and safe edits."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from mcai.cli import main
from mcai.knowledge.models import (
    KnowledgeDocument,
    Loader,
    SourceType,
    Verification,
)
from mcai.knowledge.store import KnowledgeStore

FIXTURES = Path(__file__).parent / "fixtures"


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_project_inspect_json(capsys):
    code = main(
        [
            "project",
            "inspect",
            "--project",
            str(FIXTURES / "forge_1_20_1"),
            "--json",
        ]
    )
    assert code == 0
    data = _json(capsys)
    assert data["loader"] == "forge"
    assert data["minecraft_version"] == "1.20.1"
    assert data["mod_metadata"][0]["mod_id"] == "exampleforge"


def test_project_index_and_code_search(capsys):
    assert (
        main(
            [
                "project",
                "index",
                "--project",
                str(FIXTURES / "neoforge_1_21_1"),
                "--json",
            ]
        )
        == 0
    )
    index = _json(capsys)
    assert index["project"]["loader"] == "neoforge"
    assert any(item["name"] == "ExampleBiomeModifier" for item in index["types"])

    assert (
        main(
            [
                "code",
                "search",
                "--project",
                str(FIXTURES / "neoforge_1_21_1"),
                "BiomeModifier",
                "--kind",
                "type",
                "--json",
            ]
        )
        == 0
    )
    hits = _json(capsys)
    assert hits
    assert hits[0]["kind"] == "type"
    assert "ExampleBiomeModifier" in hits[0]["name"]


def test_code_explain_type_and_symbol(capsys):
    assert (
        main(
            [
                "code",
                "explain",
                "--project",
                str(FIXTURES / "forge_1_20_1"),
                "--type",
                "ExampleForgeMod",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "ExampleForgeMod" in out
    assert "DeferredRegister" in out

    assert (
        main(
            [
                "code",
                "explain",
                "--project",
                str(FIXTURES / "forge_1_20_1"),
                "--symbol",
                "registerBiome",
            ]
        )
        == 0
    )
    assert "registerBiome" in capsys.readouterr().out


def test_code_explain_file(capsys):
    assert (
        main(
            [
                "code",
                "explain",
                "--project",
                str(FIXTURES / "forge_1_20_1"),
                "--file",
                "src/main/java/com/example/forge/ExampleForgeMod.java",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "Java file" in out
    assert "ExampleForgeMod" in out


def test_code_explain_attaches_cited_research(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    store = KnowledgeStore(db)
    document = KnowledgeDocument(
        url="https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier",
        title="NeoForge Biome Modifiers",
        content=(
            "BiomeModifier is a NeoForge interface. "
            "Use a biome modifier to add placed features to a biome."
        ),
        source_type=SourceType.OFFICIAL_DOCS,
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        retrieved_at=datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc),
    )
    store.ingest(document, [document.content])
    store.close()

    assert (
        main(
            [
                "code",
                "explain",
                "--project",
                str(FIXTURES / "neoforge_1_21_1"),
                "--type",
                "ExampleBiomeModifier",
                "--research",
                "--db",
                str(db),
                "--json",
            ]
        )
        == 0
    )
    data = _json(capsys)
    assert data["research"] is not None
    assert data["research"]["citations"]
    assert data["research"]["citations"][0]["url"].startswith("https://docs.neoforged.net")
    assert data["symbol_checks"]


def test_code_explain_without_research_db_warns_but_succeeds(tmp_path, capsys):
    assert (
        main(
            [
                "code",
                "explain",
                "--project",
                str(FIXTURES / "forge_1_20_1"),
                "--type",
                "ExampleForgeMod",
                "--research",
                "--db",
                str(tmp_path / "missing.db"),
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "Knowledge database not found" in out


def test_code_diff_apply_requires_approval_and_rolls_back(tmp_path, capsys):
    project = tmp_path / "project"
    shutil.copytree(FIXTURES / "forge_1_20_1", project)
    target = "src/main/java/com/example/forge/ExampleForgeMod.java"
    replacement = project / "replacement.txt"
    replacement.write_text("package com.example.forge;\n// replacement\n", encoding="utf-8")

    assert (
        main(
            [
                "code",
                "diff",
                "--project",
                str(project),
                "--file",
                target,
                "--content-file",
                "replacement.txt",
                "--json",
            ]
        )
        == 0
    )
    preview = _json(capsys)
    assert preview["changed"] is True
    assert " package com.example.forge;" in preview["diff"]
    assert "+++ b/" in preview["diff"]
    assert (project / target).read_text(encoding="utf-8").startswith("package")

    assert (
        main(
            [
                "code",
                "apply",
                "--project",
                str(project),
                "--file",
                target,
                "--content-file",
                "replacement.txt",
                "--json",
            ]
        )
        == 2
    )
    assert "refusing to write" in capsys.readouterr().err
    assert "MOD_ID" in (project / target).read_text(encoding="utf-8")

    assert (
        main(
            [
                "code",
                "apply",
                "--project",
                str(project),
                "--file",
                target,
                "--content-file",
                "replacement.txt",
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    applied = _json(capsys)
    assert applied["changed"] is True
    assert applied["backup"].startswith(".mcai/backups/")
    assert (project / target).read_text(encoding="utf-8") == "package com.example.forge;\n// replacement\n"

    assert (
        main(
            [
                "code",
                "rollback",
                "--project",
                str(project),
                "--backup",
                applied["backup"],
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    restored = _json(capsys)
    assert restored["changed"] is True
    assert "MOD_ID" in (project / target).read_text(encoding="utf-8")


def test_code_create_new_file_with_approval(tmp_path, capsys):
    project = tmp_path / "project"
    shutil.copytree(FIXTURES / "forge_1_20_1", project)
    target = "src/main/java/com/example/forge/NewThing.java"
    assert (
        main(
            [
                "code",
                "apply",
                "--project",
                str(project),
                "--file",
                target,
                "--create",
                "--content",
                "package com.example.forge;\npublic final class NewThing {}\n",
                "--approve",
                "--json",
            ]
        )
        == 0
    )
    data = _json(capsys)
    assert data["created"] is True
    assert (project / target).is_file()


def test_code_rejects_paths_outside_selected_project(tmp_path, capsys):
    project = tmp_path / "project"
    shutil.copytree(FIXTURES / "forge_1_20_1", project)
    code = main(
        [
            "code",
            "diff",
            "--project",
            str(project),
            "--file",
            "../outside.java",
            "--content",
            "x",
        ]
    )
    assert code == 2
    assert "must not contain" in capsys.readouterr().err


def test_missing_project_is_reported(tmp_path, capsys):
    assert main(["project", "inspect", "--project", str(tmp_path / "missing")]) == 2
    assert "does not exist" in capsys.readouterr().err
