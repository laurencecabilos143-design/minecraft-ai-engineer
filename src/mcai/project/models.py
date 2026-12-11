"""Data models for Gradle/Java project understanding and indexing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mcai.config.secrets import REDACTED, SECRET_NAME_HINTS, is_secret_name
from mcai.knowledge.models import Loader

_SECRET_HINTS = "|".join(re.escape(hint) for hint in SECRET_NAME_HINTS)
_SECRET_KEY = (
    rf"(?=(?:[A-Za-z_][\w.-]*)?(?:{_SECRET_HINTS})[\w.-]*)[A-Za-z_][\w.-]*"
)
_SECRET_ASSIGNMENT = re.compile(
    rf"(?P<prefix>(?P<key>{_SECRET_KEY})\s*[=:]\s*)"
    r"(?:(?P<quote>['\"])(?P<quoted>[^'\"]*)(?P=quote)|(?P<bare>[^'\"\r\n]+))",
    re.IGNORECASE,
)


def _rel(path: str) -> str:
    return path.replace("\\", "/")


def redact_build_text(text: str) -> str:
    """Mask secret-looking Gradle assignments before showing build files."""
    def replace(match: re.Match[str]) -> str:
        if not is_secret_name(match.group("key")):
            return match.group(0)
        quote = match.group("quote") or ""
        return f"{match.group('prefix')}{quote}{REDACTED}{quote}"

    return _SECRET_ASSIGNMENT.sub(replace, text)


@dataclass(frozen=True)
class GradleFile:
    path: str
    kind: str
    content: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "content": redact_build_text(self.content),
        }


@dataclass(frozen=True)
class GradleDependency:
    configuration: str
    coordinate: str
    group: str = ""
    name: str = ""
    version: str = ""

    @classmethod
    def parse(cls, configuration: str, coordinate: str) -> "GradleDependency":
        parts = coordinate.strip().split(":")
        group = parts[0] if len(parts) > 0 else ""
        name = parts[1] if len(parts) > 1 else ""
        version = parts[2] if len(parts) > 2 else ""
        return cls(
            configuration=configuration,
            coordinate=coordinate.strip(),
            group=group,
            name=name,
            version=version,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "configuration": self.configuration,
            "coordinate": self.coordinate,
            "group": self.group,
            "name": self.name,
            "version": self.version,
        }


@dataclass(frozen=True)
class ModDependency:
    mod_id: str
    kind: str = ""
    version_range: str = ""
    ordering: str = ""
    side: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "mod_id": self.mod_id,
            "kind": self.kind,
            "version_range": self.version_range,
            "ordering": self.ordering,
            "side": self.side,
        }


@dataclass(frozen=True)
class ModMetadata:
    path: str
    mod_id: str
    name: str = ""
    version: str = ""
    loader_version: str = ""
    description: str = ""
    dependencies: tuple[ModDependency, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "mod_id": self.mod_id,
            "name": self.name,
            "version": self.version,
            "loader_version": self.loader_version,
            "description": self.description,
            "dependencies": [dependency.to_dict() for dependency in self.dependencies],
        }


@dataclass(frozen=True)
class ProjectInfo:
    root: Path
    name: str
    loader: Loader
    minecraft_version: str = "unknown"
    loader_version: str = ""
    gradle_files: tuple[GradleFile, ...] = ()
    dependencies: tuple[GradleDependency, ...] = ()
    mod_metadata: tuple[ModMetadata, ...] = ()
    java_files: tuple[str, ...] = ()
    source_roots: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def java_count(self) -> int:
        return len(self.java_files)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": str(self.root),
            "name": self.name,
            "loader": self.loader.value,
            "minecraft_version": self.minecraft_version,
            "loader_version": self.loader_version,
            "gradle_files": [item.to_dict() for item in self.gradle_files],
            "dependencies": [item.to_dict() for item in self.dependencies],
            "mod_metadata": [item.to_dict() for item in self.mod_metadata],
            "java_files": list(self.java_files),
            "source_roots": list(self.source_roots),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class JavaField:
    name: str
    type: str
    line: int
    modifiers: tuple[str, ...] = ()
    annotations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "line": self.line,
            "modifiers": list(self.modifiers),
            "annotations": list(self.annotations),
        }


@dataclass(frozen=True)
class JavaMethod:
    name: str
    return_type: str
    parameters: tuple[str, ...]
    line: int
    end_line: int
    modifiers: tuple[str, ...] = ()
    annotations: tuple[str, ...] = ()
    constructor: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "return_type": self.return_type,
            "parameters": list(self.parameters),
            "line": self.line,
            "end_line": self.end_line,
            "modifiers": list(self.modifiers),
            "annotations": list(self.annotations),
            "constructor": self.constructor,
        }


@dataclass(frozen=True)
class JavaType:
    name: str
    kind: str
    package: str
    file: str
    line: int
    end_line: int
    parent: str | None = None
    modifiers: tuple[str, ...] = ()
    annotations: tuple[str, ...] = ()
    extends: tuple[str, ...] = ()
    implements: tuple[str, ...] = ()
    fields: tuple[JavaField, ...] = ()
    methods: tuple[JavaMethod, ...] = ()
    nested_types: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()

    @property
    def qualified_name(self) -> str:
        parts = [part for part in (self.package, self.parent, self.name) if part]
        return ".".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "qualified_name": self.qualified_name,
            "kind": self.kind,
            "package": self.package,
            "file": self.file,
            "line": self.line,
            "end_line": self.end_line,
            "parent": self.parent,
            "modifiers": list(self.modifiers),
            "annotations": list(self.annotations),
            "extends": list(self.extends),
            "implements": list(self.implements),
            "fields": [field.to_dict() for field in self.fields],
            "methods": [method.to_dict() for method in self.methods],
            "nested_types": list(self.nested_types),
            "categories": list(self.categories),
        }


@dataclass(frozen=True)
class JavaFile:
    path: str
    package: str = ""
    imports: tuple[str, ...] = ()
    static_imports: tuple[str, ...] = ()
    types: tuple[JavaType, ...] = ()
    categories: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "package": self.package,
            "imports": list(self.imports),
            "static_imports": list(self.static_imports),
            "types": [item.to_dict() for item in self.types],
            "categories": list(self.categories),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class TypeRelation:
    from_file: str
    from_type: str
    to_name: str
    kind: str
    to_file: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_file": self.from_file,
            "from_type": self.from_type,
            "to_name": self.to_name,
            "kind": self.kind,
            "to_file": self.to_file,
        }


@dataclass(frozen=True)
class ProjectIndex:
    project: ProjectInfo
    files: tuple[JavaFile, ...] = ()
    relations: tuple[TypeRelation, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def types(self) -> tuple[JavaType, ...]:
        return tuple(item for file in self.files for item in file.types)

    def find_type(self, name: str) -> JavaType | None:
        needle = name.strip()
        if not needle:
            return None
        for item in self.types:
            if item.qualified_name == needle or item.name == needle:
                return item
        lowered = needle.lower()
        for item in self.types:
            if item.qualified_name.lower() == lowered or item.name.lower() == lowered:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project.to_dict(),
            "files": [item.to_dict() for item in self.files],
            "types": [item.to_dict() for item in self.types],
            "relations": [item.to_dict() for item in self.relations],
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class CodeSearchHit:
    kind: str
    name: str
    file: str
    line: int
    detail: str = ""
    score: int = 0
    categories: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "file": self.file,
            "line": self.line,
            "detail": self.detail,
            "score": self.score,
            "categories": list(self.categories),
        }


@dataclass(frozen=True)
class SymbolCheck:
    name: str
    kind: str
    confirmed: bool
    sources: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "confirmed": self.confirmed,
            "sources": list(self.sources),
        }


@dataclass(frozen=True)
class Explanation:
    title: str
    kind: str
    file: str
    line: int
    markdown: str
    data: dict[str, Any] = field(default_factory=dict)
    research: dict[str, Any] | None = None
    symbol_checks: tuple[SymbolCheck, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "kind": self.kind,
            "file": _rel(self.file),
            "line": self.line,
            "markdown": self.markdown,
            "data": self.data,
            "research": self.research,
            "symbol_checks": [item.to_dict() for item in self.symbol_checks],
            "warnings": list(self.warnings),
        }
