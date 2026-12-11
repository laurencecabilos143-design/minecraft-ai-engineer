"""Tests for runtime Java, launch, and container environment detection."""

from __future__ import annotations

from dataclasses import replace

from mcai.config import RuntimeSettings
from mcai.knowledge.models import Loader
from mcai.project.detection import inspect_project
from mcai.runtime.environment import (
    detect_container_engine,
    detect_java_installations,
    detect_runtime_environment,
    select_java,
)
from mcai.runtime.models import JavaInstallation

from runtime_helpers import copy_project, write_fake_engine, write_jdk


def test_detects_java_installation_from_java_home(tmp_path):
    home = write_jdk(tmp_path, "17.0.10")
    installations = detect_java_installations(
        env={"JAVA_HOME": str(home)}, which=lambda name: None
    )

    matches = [
        item
        for item in installations
        if item.source == "JAVA_HOME" and item.home == str(home.resolve())
    ]
    assert len(matches) == 1
    item = matches[0]
    assert item.major == 17
    assert item.version == "17.0.10"
    assert item.is_jdk is True


def test_select_java_prefers_required_major():
    items = (
        JavaInstallation(None, None, None, "21", 21, "test", True),
        JavaInstallation(None, None, None, "17", 17, "test", True),
    )
    assert select_java(items, 17).major == 17
    assert select_java(items, 21).major == 21


def test_detects_container_engine_and_missing_engine(tmp_path):
    engine = write_fake_engine(tmp_path)
    found = detect_container_engine("auto", which=lambda name: str(engine) if name == "docker" else None)
    assert found.available is True
    assert found.name == "docker"
    assert found.path == str(engine)

    missing = detect_container_engine("auto", which=lambda name: None)
    assert missing.available is False
    assert missing.name == "auto"


def test_inspects_supported_forge_target(tmp_path):
    project_root = copy_project(tmp_path, "forge_1_20_1")
    java_home = write_jdk(tmp_path, "17.0.10")
    engine = write_fake_engine(tmp_path)
    environment = detect_runtime_environment(
        inspect_project(project_root),
        RuntimeSettings(
            image_client="test/client:latest",
            image_server="test/server:latest",
        ),
        env={"JAVA_HOME": str(java_home)},
        which=lambda name: str(engine) if name == "docker" else None,
    )

    assert environment.supported_target is True
    assert environment.loader == "forge"
    assert environment.minecraft_version == "1.20.1"
    assert environment.required_java == 17
    assert environment.java_compatible is True
    assert environment.selected_java.major == 17
    assert environment.container_engine.available is True
    assert environment.launch_configs[0].task == "runServer"
    assert environment.launch_configs[0].available is True
    assert environment.launch_configs[1].task == "runClient"
    assert environment.launch_configs[1].requires_display is True


def test_neoforge_flags_java_17_as_incompatible(tmp_path):
    project_root = copy_project(tmp_path, "neoforge_1_21_1")
    java_home = write_jdk(tmp_path, "17.0.10")
    engine = write_fake_engine(tmp_path)
    environment = detect_runtime_environment(
        inspect_project(project_root),
        RuntimeSettings(
            image_client="test/client:latest",
            image_server="test/server:latest",
        ),
        env={"JAVA_HOME": str(java_home)},
        which=lambda name: str(engine) if name == "docker" else None,
    )

    assert environment.required_java == 21
    assert environment.java_compatible is False
    assert any("Java 17" in item for item in environment.errors)
    assert all(not item.available for item in environment.launch_configs)


def test_missing_engine_and_images_are_reported(tmp_path):
    project_root = copy_project(tmp_path)
    environment = detect_runtime_environment(
        inspect_project(project_root),
        RuntimeSettings(),
        env={},
        which=lambda name: None,
    )

    assert environment.container_engine.available is False
    assert "Container engine (docker or podman)" in environment.missing_dependencies
    assert "Client runtime container image (`runtime.image_client`)" in environment.missing_dependencies
    assert "Server runtime container image (`runtime.image_server`)" in environment.missing_dependencies
    assert any("No docker or podman" in item for item in environment.errors)


def test_host_backend_requires_permission_jdk_and_display(tmp_path):
    project_root = copy_project(tmp_path)
    java_home = write_jdk(tmp_path, "17.0.10")
    base = RuntimeSettings(backend="host", allow_host_execution=True, display=":99")
    environment = detect_runtime_environment(
        inspect_project(project_root),
        base,
        env={"JAVA_HOME": str(java_home)},
        which=lambda name: None,
    )
    assert environment.backend == "host"
    assert environment.host_execution_allowed is True
    assert environment.errors == ()
    assert all(item.available for item in environment.launch_configs)

    no_display = detect_runtime_environment(
        inspect_project(project_root),
        RuntimeSettings(backend="host", allow_host_execution=True),
        env={"JAVA_HOME": str(java_home)},
        which=lambda name: None,
    )
    assert no_display.launch_configs[0].available is True
    assert no_display.launch_configs[1].available is False
    assert any("runtime.display" in item for item in no_display.warnings)

    disabled = detect_runtime_environment(
        inspect_project(project_root),
        RuntimeSettings(backend="host", display=":99"),
        env={"JAVA_HOME": str(java_home)},
        which=lambda name: None,
    )
    assert any("Host execution is disabled" in item for item in disabled.errors)
    assert all(not item.available for item in disabled.launch_configs)


def test_unsupported_target_is_an_error(tmp_path):
    project_root = copy_project(tmp_path)
    project = replace(inspect_project(project_root), minecraft_version="1.19.2")
    environment = detect_runtime_environment(
        project,
        RuntimeSettings(),
        env={},
        which=lambda name: None,
    )

    assert environment.loader == Loader.FORGE.value
    assert environment.supported_target is False
    assert any("Unsupported runtime target" in item for item in environment.errors)
    assert all(not item.available for item in environment.launch_configs)
