"""Tests for Gradle/Minecraft project detection."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcai.errors import ProjectError
from mcai.knowledge.models import Loader
from mcai.project.detection import inspect_project

FIXTURES = Path(__file__).parent / "fixtures"


def test_forge_project_detection():
    project = inspect_project(FIXTURES / "forge_1_20_1")
    assert project.name == "exampleforge"
    assert project.loader is Loader.FORGE
    assert project.minecraft_version == "1.20.1"
    assert project.loader_version == "47.2.0"
    assert "net.minecraftforge:forge:1.20.1-47.2.0" in {
        dependency.coordinate for dependency in project.dependencies
    }
    assert project.mod_metadata[0].mod_id == "exampleforge"
    assert project.mod_metadata[0].name == "Example Forge Fixture"
    assert len(project.java_files) == 3
    assert project.source_roots == ("src/main/java",)
    assert not project.warnings


def test_neoforge_project_detection_with_kotlin_gradle():
    project = inspect_project(FIXTURES / "neoforge_1_21_1")
    assert project.name == "exampleneoforge"
    assert project.loader is Loader.NEOFORGE
    assert project.minecraft_version == "1.21.1"
    assert project.loader_version == "21.1.80"
    assert any(
        dependency.coordinate == "org.jetbrains:annotations:24.1.0"
        for dependency in project.dependencies
    )
    assert project.mod_metadata[0].mod_id == "exampleneoforge"
    assert len(project.java_files) == 3
    assert project.source_roots == ("src/main/java",)


def test_missing_gradle_files_is_an_error(tmp_path):
    with pytest.raises(ProjectError, match="no Gradle files"):
        inspect_project(tmp_path)


def test_missing_directory_is_an_error(tmp_path):
    with pytest.raises(ProjectError, match="does not exist"):
        inspect_project(tmp_path / "missing")


def test_unknown_loader_and_version_are_reported(tmp_path):
    (tmp_path / "build.gradle").write_text(
        "plugins { id 'java' }\ndependencies { implementation 'com.example:demo:1.0' }\n",
        encoding="utf-8",
    )
    project = inspect_project(tmp_path)
    assert project.loader is Loader.GENERAL
    assert project.minecraft_version == "unknown"
    assert any("Minecraft version" in warning for warning in project.warnings)
    assert any("Forge, NeoForge, or Fabric" in warning for warning in project.warnings)


def test_neoforge_coordinate_infers_minecraft_version(tmp_path):
    (tmp_path / "build.gradle").write_text(
        "plugins { id 'java' }\n"
        "dependencies { implementation 'net.neoforged:neoforge:21.1.80' }\n",
        encoding="utf-8",
    )
    project = inspect_project(tmp_path)
    assert project.loader is Loader.NEOFORGE
    assert project.minecraft_version == "1.21.1"
    assert project.loader_version == "21.1.80"


def test_build_file_output_redacts_secret_assignments(tmp_path):
    (tmp_path / "build.gradle").write_text(
        "plugins { id 'java' }\n"
        "apiKey = 'super-secret-value'\n",
        encoding="utf-8",
    )
    project = inspect_project(tmp_path)
    content = project.to_dict()["gradle_files"][0]["content"]
    assert "super-secret-value" not in content
    assert "***REDACTED***" in content


def test_java_only_project_is_inspected_with_warnings(tmp_path):
    source = tmp_path / "src" / "main" / "java" / "demo"
    source.mkdir(parents=True)
    (source / "Demo.java").write_text(
        "package demo;\npublic class Demo {}\n", encoding="utf-8"
    )
    project = inspect_project(tmp_path)
    assert project.loader is Loader.GENERAL
    assert project.java_files == ("src/main/java/demo/Demo.java",)
    assert any("No Gradle files" in warning for warning in project.warnings)
