"""Tests for Gradle task restrictions and build error analysis."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcai.build.diagnostics import analyze_build_output, diagnostics_query
from mcai.build.tasks import (
    SAFE_TASKS,
    build_arguments,
    requires_approval,
    validate_tasks,
)
from mcai.errors import BuildError


def test_task_allowlist_and_defaults():
    assert validate_tasks([]) == ("build",)
    assert validate_tasks(["compileJava", "test"]) == ("compileJava", "test")
    assert "clean" in SAFE_TASKS
    assert requires_approval(("clean",)) is True
    assert requires_approval(("build",)) is False


@pytest.mark.parametrize(
    "task",
    ["runClient", "runServer", "--init-script", "build --stacktrace", "task=value"],
)
def test_task_allowlist_rejects_unsafe_or_unlisted_tasks(task):
    with pytest.raises(BuildError):
        validate_tasks([task])


def test_build_arguments_only_add_safe_flags():
    assert build_arguments(("compileJava",), offline=True, stacktrace=True) == (
        "--no-daemon",
        "--offline",
        "--stacktrace",
        "compileJava",
    )


def test_parses_java_error_with_source_context(tmp_path):
    source = tmp_path / "src" / "main" / "java" / "com" / "example" / "Broken.java"
    source.parent.mkdir(parents=True)
    source.write_text(
        "package com.example;\n\npublic class Broken {\n"
        "    void run() { missing(); }\n}\n",
        encoding="utf-8",
    )
    output = (
        "src/main/java/com/example/Broken.java:4: error: cannot find symbol\n"
        "    symbol: method missing()\n"
        "BUILD FAILED\n"
    )

    diagnostics = analyze_build_output(output, tmp_path)

    assert len(diagnostics) == 1
    item = diagnostics[0]
    assert item.category == "java_compilation"
    assert item.severity == "error"
    assert item.file == "src/main/java/com/example/Broken.java"
    assert item.line == 4
    assert "cannot find symbol" in item.message
    assert "missing()" in (item.source_excerpt or "")
    assert "mcai code explain" in item.suggestion


def test_parses_dependency_and_java_compatibility_failures(tmp_path):
    output = (
        "FAILURE: Build failed with an exception.\n"
        "What went wrong:\n"
        "Could not resolve all files for configuration ':compileClasspath'.\n"
        "Unsupported class file major version 65\n"
    )

    diagnostics = analyze_build_output(output, tmp_path)

    categories = {item.category for item in diagnostics}
    assert "gradle_configuration" in categories
    assert "missing_dependency" in categories
    assert "java_compatibility" in categories
    assert diagnostics_query(diagnostics)


def test_timeout_adds_diagnostic(tmp_path):
    diagnostics = analyze_build_output("", tmp_path, timed_out=True)
    assert len(diagnostics) == 1
    assert diagnostics[0].category == "timeout"


def test_outside_source_path_is_not_read(tmp_path):
    outside = tmp_path.parent / "outside-secret.java"
    outside.write_text("class Outside {}\n", encoding="utf-8")
    output = f"{outside}:1: error: cannot find symbol\n"

    diagnostics = analyze_build_output(output, tmp_path)

    assert diagnostics
    assert diagnostics[0].inside_project is False
    assert diagnostics[0].source_excerpt is None
