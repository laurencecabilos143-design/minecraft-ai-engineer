"""Explicit Gradle task and flag allowlists for build execution."""

from __future__ import annotations

import re

from mcai.errors import BuildError

SAFE_TASKS: frozenset[str] = frozenset(
    {
        "help",
        "tasks",
        "projects",
        "properties",
        "dependencies",
        "buildEnvironment",
        "compileJava",
        "compileTestJava",
        "compileKotlin",
        "compileTestKotlin",
        "processResources",
        "processTestResources",
        "classes",
        "testClasses",
        "test",
        "check",
        "assemble",
        "jar",
        "build",
        "clean",
    }
)
DESTRUCTIVE_TASKS: frozenset[str] = frozenset({"clean"})
_TASK_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_:.-]*$")


def validate_tasks(tasks: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    """Return a safe, non-empty task list or raise BuildError."""
    selected = tuple(tasks or ("build",))
    if not selected:
        selected = ("build",)
    cleaned: list[str] = []
    for task in selected:
        if not isinstance(task, str) or not task.strip():
            raise BuildError("Gradle task names must be non-empty strings")
        task = task.strip()
        if task.startswith("-") or "=" in task or any(char.isspace() for char in task):
            raise BuildError(
                f"Gradle task names must not contain flags, assignments, or whitespace: {task!r}"
            )
        if not _TASK_RE.fullmatch(task):
            raise BuildError(f"invalid Gradle task name: {task!r}")
        if task not in SAFE_TASKS:
            allowed = ", ".join(sorted(SAFE_TASKS))
            raise BuildError(
                f"Gradle task is not in the allowlist: {task!r}. Allowed tasks: {allowed}"
            )
        if task not in cleaned:
            cleaned.append(task)
    return tuple(cleaned)


def requires_approval(tasks: tuple[str, ...]) -> bool:
    """Return True when the task set can delete build outputs."""
    return any(task in DESTRUCTIVE_TASKS for task in tasks)


def build_arguments(
    tasks: tuple[str, ...],
    *,
    offline: bool = False,
    stacktrace: bool = False,
) -> tuple[str, ...]:
    """Build Gradle arguments from allowlisted tasks and safe flags only."""
    arguments: list[str] = ["--no-daemon"]
    if offline:
        arguments.append("--offline")
    if stacktrace:
        arguments.append("--stacktrace")
    arguments.extend(tasks)
    return tuple(arguments)
