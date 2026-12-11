"""Path-confined source edits with diffs, backups, and explicit approval."""

from __future__ import annotations

import difflib
import json
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcai.errors import ProjectError

_MAX_FILE_BYTES = 2_000_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def unified_diff(old: str, new: str, relative_path: str) -> str:
    """Return a readable unified diff for one project file."""
    old_lines = old.splitlines(keepends=True)
    new_lines = new.splitlines(keepends=True)
    chunks = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=f"a/{relative_path}",
        tofile=f"b/{relative_path}",
    )
    text = "".join(chunks)
    if old and not old.endswith("\n") and text:
        text += "\n\\ No newline at end of file\n"
    return text


@dataclass(frozen=True)
class EditResult:
    path: str
    changed: bool
    diff: str = ""
    backup: str | None = None
    created: bool = False
    approved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "changed": self.changed,
            "diff": self.diff,
            "backup": self.backup,
            "created": self.created,
            "approved": self.approved,
        }


class ProjectEditor:
    """Read and edit files only inside an explicitly selected project root."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ProjectError(f"project directory does not exist: {root}")
        self.backup_root = self.root / ".mcai" / "backups"

    def resolve(self, path: str | Path, *, must_exist: bool = False) -> Path:
        raw = Path(path)
        if raw.is_absolute():
            raise ProjectError("file paths must be relative to the selected project")
        if "\x00" in str(raw):
            raise ProjectError("file paths must not contain NUL bytes")
        if any(part == ".." for part in raw.parts):
            raise ProjectError("file paths must not contain '..'")
        target = (self.root / raw).resolve()
        if not target.is_relative_to(self.root):
            raise ProjectError("file path escapes the selected project")
        if must_exist and not target.is_file():
            raise ProjectError(f"file does not exist in the selected project: {path}")
        return target

    def relative(self, path: str | Path) -> str:
        return self.resolve(path).relative_to(self.root).as_posix()

    def read(self, path: str | Path) -> str:
        target = self.resolve(path, must_exist=True)
        try:
            if target.stat().st_size > _MAX_FILE_BYTES:
                raise ProjectError(f"file is too large to edit safely: {path}")
            return target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ProjectError(f"file is not UTF-8 text: {path}") from exc
        except OSError as exc:
            raise ProjectError(f"cannot read {path}: {exc}") from exc

    def preview(
        self,
        path: str | Path,
        new_content: str,
        *,
        create: bool = False,
    ) -> EditResult:
        if len(new_content.encode("utf-8")) > _MAX_FILE_BYTES:
            raise ProjectError(f"replacement content is too large to edit safely: {path}")
        target = self.resolve(path, must_exist=not create)
        exists = target.exists()
        if not exists and not create:
            raise ProjectError(f"file does not exist; use --create: {path}")
        old = self.read(path) if exists else ""
        relative = target.relative_to(self.root).as_posix()
        return EditResult(
            path=relative,
            changed=old != new_content,
            diff=unified_diff(old, new_content, relative),
            created=not exists,
        )

    def apply(
        self,
        path: str | Path,
        new_content: str,
        *,
        create: bool = False,
        approve: bool = False,
    ) -> EditResult:
        preview = self.preview(path, new_content, create=create)
        if not preview.changed:
            return EditResult(
                path=preview.path,
                changed=False,
                created=preview.created,
                approved=approve,
            )
        if not approve:
            raise ProjectError(
                "refusing to write source without explicit approval; re-run with --approve"
            )
        target = self.resolve(path)
        old = self.read(path) if target.exists() else ""
        backup = self._backup(target, old, existed=target.exists(), diff=preview.diff)
        self._write_atomic(target, new_content)
        return EditResult(
            path=preview.path,
            changed=True,
            diff=preview.diff,
            backup=backup,
            created=preview.created,
            approved=True,
        )

    def rollback(self, backup: str | Path, *, approve: bool = False) -> EditResult:
        backup_path = Path(backup)
        if backup_path.is_absolute():
            resolved = backup_path.resolve()
        else:
            resolved = (self.root / backup_path).resolve()
        if not resolved.is_relative_to(self.backup_root):
            raise ProjectError("backup path must be inside .mcai/backups in the selected project")
        backup_dir = resolved.parent if resolved.name == "manifest.json" else resolved
        manifest_path = backup_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ProjectError(f"backup manifest not found: {manifest_path}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"cannot read backup manifest: {exc}") from exc
        relative = str(manifest.get("relative_path", ""))
        existed = bool(manifest.get("existed", False))
        target = self.resolve(relative)
        if not approve:
            raise ProjectError(
                f"refusing to roll back {relative} without explicit approval; "
                "re-run with --approve"
            )
        if existed:
            source = backup_dir / relative
            if not source.is_file():
                raise ProjectError(f"backup file not found: {source}")
            content = source.read_text(encoding="utf-8")
            self._write_atomic(target, content)
            created = False
        else:
            if target.exists():
                target.unlink()
            content = ""
            created = True
        return EditResult(
            path=relative,
            changed=True,
            backup=backup_dir.relative_to(self.root).as_posix(),
            created=created,
            approved=True,
        )

    def backup_info(self, backup: str | Path) -> dict[str, Any]:
        backup_path = Path(backup)
        resolved = (
            backup_path.resolve()
            if backup_path.is_absolute()
            else (self.root / backup_path).resolve()
        )
        if not resolved.is_relative_to(self.backup_root):
            raise ProjectError("backup path must be inside .mcai/backups in the selected project")
        backup_dir = resolved.parent if resolved.name == "manifest.json" else resolved
        manifest_path = backup_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ProjectError(f"backup manifest not found: {manifest_path}")
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"cannot read backup manifest: {exc}") from exc
        data["backup"] = backup_dir.relative_to(self.root).as_posix()
        return data

    def _backup(self, target: Path, old: str, *, existed: bool, diff: str) -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup_dir = self.backup_root / timestamp
        counter = 1
        while backup_dir.exists():
            backup_dir = self.backup_root / f"{timestamp}-{counter}"
            counter += 1
        relative = target.relative_to(self.root)
        backup_dir.mkdir(parents=True, exist_ok=True)
        if existed:
            destination = backup_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, destination)
        manifest = {
            "relative_path": relative.as_posix(),
            "existed": existed,
            "created_at": _now(),
            "diff": diff,
        }
        (backup_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return backup_dir.relative_to(self.root).as_posix()

    @staticmethod
    def _write_atomic(target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.mcai-{os.getpid()}.tmp")
        try:
            temporary.write_text(content, encoding="utf-8")
            if target.exists():
                shutil.copymode(target, temporary)
            os.replace(temporary, target)
        except OSError as exc:
            if temporary.exists():
                temporary.unlink(missing_ok=True)
            raise ProjectError(f"cannot write {target}: {exc}") from exc
