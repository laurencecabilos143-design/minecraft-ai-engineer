"""Tests for path-confined source editing, backups, and rollback."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcai.errors import ProjectError
from mcai.project.editing import ProjectEditor, unified_diff


def make_project(tmp_path: Path) -> Path:
    (tmp_path / "build.gradle").write_text("plugins { id 'java' }\n", encoding="utf-8")
    source = tmp_path / "src" / "main" / "java" / "demo"
    source.mkdir(parents=True)
    (source / "Demo.java").write_text(
        "package demo;\n\npublic class Demo {\n    int value = 1;\n}\n",
        encoding="utf-8",
    )
    return tmp_path


def test_unified_diff_has_project_relative_headers():
    diff = unified_diff("a\n", "b\n", "src/Demo.java")
    assert "--- a/src/Demo.java" in diff
    assert "+++ b/src/Demo.java" in diff
    assert "-a" in diff
    assert "+b" in diff


def test_preview_does_not_write(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    target = "src/main/java/demo/Demo.java"
    original = editor.read(target)
    result = editor.preview(target, original + "\n// changed\n")
    assert result.changed
    assert result.diff
    assert editor.read(target) == original


def test_apply_requires_approval_and_creates_backup(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    target = "src/main/java/demo/Demo.java"
    new_content = "package demo;\n\npublic class Demo {\n    int value = 2;\n}\n"
    with pytest.raises(ProjectError, match="approval"):
        editor.apply(target, new_content)
    assert "value = 1" in editor.read(target)

    result = editor.apply(target, new_content, approve=True)
    assert result.changed
    assert result.backup is not None
    assert "value = 2" in editor.read(target)
    backup = root / result.backup
    assert (backup / "manifest.json").is_file()
    assert (backup / target).is_file()

    with pytest.raises(ProjectError, match="approval"):
        editor.rollback(result.backup)
    assert "value = 2" in editor.read(target)

    restored = editor.rollback(result.backup, approve=True)
    assert restored.changed
    assert "value = 1" in editor.read(target)


def test_create_and_rollback_new_file(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    target = "src/main/java/demo/NewThing.java"
    result = editor.apply(
        target,
        "package demo;\npublic final class NewThing {}\n",
        create=True,
        approve=True,
    )
    assert result.created
    assert (root / target).is_file()

    editor.rollback(result.backup, approve=True)
    assert not (root / target).exists()


def test_no_change_does_not_create_backup(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    target = "src/main/java/demo/Demo.java"
    result = editor.apply(target, editor.read(target), approve=True)
    assert not result.changed
    assert result.backup is None
    assert not (root / ".mcai" / "backups").exists()


def test_paths_cannot_escape_project(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    with pytest.raises(ProjectError, match="relative"):
        editor.resolve(tmp_path.parent / "outside.java")
    with pytest.raises(ProjectError, match="\\.\\."):
        editor.resolve("../outside.java")
    outside = tmp_path.parent / "outside.java"
    outside.write_text("outside\n", encoding="utf-8")
    link = root / "outside-link.java"
    link.symlink_to(outside)
    with pytest.raises(ProjectError, match="escapes"):
        editor.resolve("outside-link.java")


def test_rollback_path_must_be_inside_backups(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    with pytest.raises(ProjectError, match="backup path"):
        editor.rollback("src/main/java/demo/Demo.java", approve=True)


def test_content_file_is_read_inside_project(tmp_path):
    root = make_project(tmp_path)
    editor = ProjectEditor(root)
    (root / "replacement.txt").write_text("replacement\n", encoding="utf-8")
    assert editor.read("replacement.txt") == "replacement\n"
    with pytest.raises(ProjectError, match="relative"):
        editor.read(tmp_path.parent / "outside.txt")
