"""Command validation and policy enforcement."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from mcai.config.models import ExecutionPolicy
from mcai.errors import CommandRejected


@dataclass(frozen=True)
class ResolvedCommand:
    """A command that passed policy checks and is ready to run."""

    argv: tuple[str, ...]
    executable: Path
    cwd: Path
    env: dict[str, str]


def validate_argv(argv: Sequence[str] | str) -> tuple[str, ...]:
    """Validate that argv is a non-empty sequence of non-empty strings."""
    if isinstance(argv, str):
        raise CommandRejected("command must be a list of arguments, not a string")
    try:
        items = tuple(argv)
    except TypeError as exc:
        raise CommandRejected("command must be a sequence of arguments") from exc
    if not items:
        raise CommandRejected("command must not be empty")
    for item in items:
        if not isinstance(item, str):
            raise CommandRejected("every command argument must be a string")
        if item == "":
            raise CommandRejected("command arguments must not be empty strings")
        if "\x00" in item:
            raise CommandRejected("command arguments must not contain NUL bytes")
    return items


def resolve_executable(name: str) -> Path | None:
    """Resolve an executable name or explicit path to an absolute path.

    Bare names are resolved only through ``PATH``; they never pick up a
    same-named file from the current directory.
    """
    if _has_path_separator(name):
        candidate = Path(name).expanduser()
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
        return None
    found = shutil.which(name)
    if found:
        return Path(found).resolve()
    return None


def _has_path_separator(value: str) -> bool:
    return os.sep in value or (os.altsep is not None and os.altsep in value)


def _is_allowed(
    policy: ExecutionPolicy,
    executable: Path,
    requested_name: str,
    resolved_name: str,
) -> bool:
    for entry in policy.allowed_executables:
        if not _has_path_separator(entry) and entry.lower() in {
            requested_name,
            resolved_name,
        }:
            return True
        resolved_entry = resolve_executable(entry)
        if resolved_entry is not None and resolved_entry == executable:
            return True
    return False


def resolve_cwd(policy: ExecutionPolicy, cwd: str | Path | None) -> Path:
    """Resolve and confine the working directory."""
    if cwd is None:
        workdir = (
            policy.workspace_root.expanduser().resolve()
            if policy.workspace_root is not None
            else Path.cwd().resolve()
        )
    else:
        workdir = Path(cwd).expanduser().resolve()

    if not workdir.is_dir():
        raise CommandRejected(
            f"working directory does not exist or is not a directory: {workdir}"
        )
    if policy.workspace_root is not None:
        root = policy.workspace_root.expanduser().resolve()
        if not workdir.is_relative_to(root):
            raise CommandRejected(
                f"working directory is outside the workspace root: {workdir}"
            )
    return workdir


def build_env(
    policy: ExecutionPolicy,
    overrides: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Build a child environment containing only allowlisted variables."""
    if overrides is not None and not isinstance(overrides, Mapping):
        raise CommandRejected("env must be a mapping of strings to strings")

    allowed = set(policy.env_allowlist)
    child = {key: os.environ[key] for key in allowed if key in os.environ}
    for key, value in (overrides or {}).items():
        if not isinstance(key, str) or key not in allowed:
            raise CommandRejected(
                f"environment variable is not allowed by policy: {key}"
            )
        if not isinstance(value, str):
            raise CommandRejected(
                f"environment variable value must be a string: {key}"
            )
        if "\x00" in value:
            raise CommandRejected(
                f"environment variable contains a NUL byte: {key}"
            )
        child[key] = value
    return child


def enforce_policy(
    policy: ExecutionPolicy,
    argv: Sequence[str] | str,
    *,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> ResolvedCommand:
    """Validate a command against the policy and return a resolved command."""
    items = validate_argv(argv)
    executable = resolve_executable(items[0])
    if executable is None:
        raise CommandRejected(
            f"executable not found or not executable: {items[0]}"
        )

    requested_name = Path(items[0]).name.lower()
    resolved_name = executable.name.lower()
    denied = {entry.lower() for entry in policy.denied_executables}
    if requested_name in denied or resolved_name in denied:
        raise CommandRejected(f"executable is denied by policy: {items[0]}")

    if not policy.allowed_executables:
        raise CommandRejected(
            "no executables are allowed; configure execution.allowed_executables"
        )
    if not _is_allowed(policy, executable, requested_name, resolved_name):
        raise CommandRejected(
            f"executable is not in the allowlist: {items[0]}"
        )

    return ResolvedCommand(
        argv=items,
        executable=executable,
        cwd=resolve_cwd(policy, cwd),
        env=build_env(policy, env),
    )
