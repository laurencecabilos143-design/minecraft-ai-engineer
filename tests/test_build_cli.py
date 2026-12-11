"""CLI tests for safe build commands."""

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


def copy_project(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURES / "forge_1_20_1", target)
    wrapper = target / "gradlew"
    wrapper.write_text(
        "#!/usr/bin/env python3\nprint('BUILD SUCCESSFUL')\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return target


def write_config(tmp_path: Path) -> Path:
    config = tmp_path / "mcai.toml"
    config.write_text(
        "[execution]\n"
        'allowed_executables = ["gradlew"]\n'
        f'workspace_root = "{tmp_path}"\n'
        "timeout_seconds = 10\n"
        'env_allowlist = ["PATH", "HOME", "LANG", "JAVA_HOME", "GRADLE_USER_HOME"]\n',
        encoding="utf-8",
    )
    return config


def test_build_inspect_json(capsys):
    code = main(
        [
            "build",
            "inspect",
            "--project",
            str(FIXTURES / "neoforge_1_21_1"),
            "--json",
        ]
    )
    assert code == 0
    data = _json(capsys)
    assert data["loader"] == "neoforge"
    assert data["minecraft_version"] == "1.21.1"
    assert data["required_java"] == 21


def test_build_setup_writes_only_local_metadata(tmp_path, capsys):
    project = copy_project(tmp_path)
    code = main(["build", "setup", "--project", str(project), "--json"])
    assert code == 0
    data = _json(capsys)
    assert data["metadata_path"] == ".mcai/build/environment.json"
    assert (project / data["metadata_path"]).is_file()
    assert (project / "build.gradle").is_file()


def test_build_run_and_report_json(tmp_path, capsys):
    project = copy_project(tmp_path)
    config = write_config(tmp_path)

    code = main(
        [
            "--config",
            str(config),
            "build",
            "run",
            "--project",
            str(project),
            "--task",
            "compileJava",
            "--json",
        ]
    )
    assert code == 0
    report = _json(capsys)
    assert report["success"] is True
    assert report["gradle_confirmed"] is True
    assert report["tasks"] == ["compileJava"]

    code = main(
        [
            "--config",
            str(config),
            "build",
            "report",
            "--project",
            str(project),
            "--json",
        ]
    )
    assert code == 0
    latest = _json(capsys)
    assert latest["run_id"] == report["run_id"]
    assert latest["success"] is True


def test_build_clean_requires_approval(tmp_path, capsys):
    project = copy_project(tmp_path)
    config = write_config(tmp_path)

    code = main(
        [
            "--config",
            str(config),
            "build",
            "clean",
            "--project",
            str(project),
        ]
    )
    assert code == 2
    assert "--approve" in capsys.readouterr().err


def test_build_rejects_unlisted_task(tmp_path, capsys):
    project = copy_project(tmp_path)
    config = write_config(tmp_path)

    code = main(
        [
            "--config",
            str(config),
            "build",
            "run",
            "--project",
            str(project),
            "--task",
            "runClient",
        ]
    )
    assert code == 2
    assert "allowlist" in capsys.readouterr().err


def test_build_report_research_without_database(tmp_path, capsys):
    project = copy_project(tmp_path)
    config = write_config(tmp_path)
    assert (
        main(
            [
                "--config",
                str(config),
                "build",
                "run",
                "--project",
                str(project),
                "--task",
                "compileJava",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    code = main(
        [
            "--config",
            str(config),
            "build",
            "report",
            "--project",
            str(project),
            "--research",
            "--db",
            str(tmp_path / "missing.db"),
            "--json",
        ]
    )
    assert code == 0
    data = _json(capsys)
    assert data["research"] is None
    assert data["research_warnings"]


def test_build_report_attaches_cited_research(tmp_path, capsys):
    project = copy_project(tmp_path)
    wrapper = project / "gradlew"
    wrapper.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "print('src/main/java/com/example/forge/ExampleForgeMod.java:4: error: cannot find symbol', file=sys.stderr)\n"
        "print('BUILD FAILED', file=sys.stderr)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    config = write_config(tmp_path)
    db = tmp_path / "knowledge.db"
    store = KnowledgeStore(db)
    document = KnowledgeDocument(
        url="https://docs.minecraftforge.net/en/1.20.1/gettingstarted/",
        title="Forge getting started",
        content=(
            "When Java reports cannot find symbol, check the import and verify the "
            "Forge API for Minecraft 1.20.1."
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

    assert (
        main(
            [
                "--config",
                str(config),
                "build",
                "run",
                "--project",
                str(project),
                "--task",
                "compileJava",
                "--json",
            ]
        )
        == 1
    )
    capsys.readouterr()
    code = main(
        [
            "--config",
            str(config),
            "build",
            "report",
            "--project",
            str(project),
            "--research",
            "--db",
            str(db),
            "--json",
        ]
    )
    assert code == 1
    data = _json(capsys)
    assert data["research"] is not None
    assert data["research"]["citations"]
    assert data["research"]["citations"][0]["url"].startswith("https://docs.minecraftforge.net")
