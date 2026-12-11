"""Tests for Java/Gradle build environment detection."""

from __future__ import annotations

import os
import shutil
from dataclasses import replace
from pathlib import Path

from mcai.build.environment import detect_build_environment, required_java_for
from mcai.project.detection import inspect_project

FIXTURES = Path(__file__).parent / "fixtures"


def copy_project(tmp_path: Path, name: str) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURES / name, target)
    return target


def write_wrapper(project: Path) -> None:
    wrapper = project / "gradlew"
    wrapper.write_text(
        "#!/usr/bin/env python3\nprint('BUILD SUCCESSFUL')\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)


def write_wrapper_properties(project: Path, version: str = "8.8") -> None:
    wrapper_dir = project / "gradle" / "wrapper"
    wrapper_dir.mkdir(parents=True)
    (wrapper_dir / "gradle-wrapper.properties").write_text(
        "distributionUrl=https\\://services.gradle.org/distributions/"
        f"gradle-{version}-bin.zip\n",
        encoding="utf-8",
    )


def write_jdk(tmp_path: Path, version: str) -> Path:
    home = tmp_path / "jdk"
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "java").write_text("", encoding="utf-8")
    (home / "bin" / "javac").write_text("", encoding="utf-8")
    (home / "release").write_text(
        f'JAVA_VERSION="{version}"\nIMPLEMENTOR="Test JDK"\n', encoding="utf-8"
    )
    return home


def test_required_java_for_supported_targets():
    assert required_java_for("1.20.1") == 17
    assert required_java_for("1.21.1") == 21
    assert required_java_for("1.20.6") == 21
    assert required_java_for("1.16.5") == 8
    assert required_java_for("not-a-version") is None


def test_detects_java_wrapper_and_compatibility(tmp_path):
    project = copy_project(tmp_path, "forge_1_20_1")
    write_wrapper(project)
    write_wrapper_properties(project, "8.8")
    home = write_jdk(tmp_path, "17.0.10")
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "JAVA_HOME": str(home)}

    environment = detect_build_environment(
        inspect_project(project), env=env, which=lambda name: None
    )

    assert environment.java.major == 17
    assert environment.java.version == "17.0.10"
    assert environment.required_java == 17
    assert environment.java_compatible is True
    assert environment.gradle.wrapper_version == "8.8"
    assert environment.gradle.wrapper_executable is True
    assert environment.gradle_source == "wrapper"
    assert environment.missing_dependencies == ()


def test_flags_old_java_for_neoforge(tmp_path):
    project = copy_project(tmp_path, "neoforge_1_21_1")
    write_wrapper(project)
    home = write_jdk(tmp_path, "17.0.10")
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "JAVA_HOME": str(home)}

    environment = detect_build_environment(
        inspect_project(project), env=env, which=lambda name: None
    )

    assert environment.required_java == 21
    assert environment.java_compatible is False
    assert any("too old" in error for error in environment.errors)


def test_reports_missing_gradle(tmp_path):
    project = copy_project(tmp_path, "forge_1_20_1")
    environment = detect_build_environment(
        inspect_project(project),
        env={"PATH": "", "HOME": str(tmp_path)},
        which=lambda name: None,
    )

    assert environment.gradle_source == "missing"
    assert environment.gradle_executable is None
    assert any("No Gradle wrapper" in error for error in environment.errors)


def test_reports_missing_loader_dependency(tmp_path):
    project = copy_project(tmp_path, "forge_1_20_1")
    write_wrapper(project)
    inspected = inspect_project(project)
    stripped = replace(
        inspected,
        dependencies=(),
        gradle_files=tuple(
            replace(item, content=item.content.replace("net.minecraftforge.gradle", ""))
            for item in inspected.gradle_files
        ),
    )
    environment = detect_build_environment(
        stripped,
        env={"PATH": "", "HOME": str(tmp_path)},
        which=lambda name: None,
    )

    assert any("Forge dependency" in item for item in environment.missing_dependencies)
