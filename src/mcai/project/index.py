"""Build a navigable Java index and resolve source relationships."""

from __future__ import annotations

import re
from mcai.errors import ProjectError

from .java import JavaParser
from .models import (
    CodeSearchHit,
    JavaFile,
    JavaType,
    ProjectIndex,
    ProjectInfo,
    TypeRelation,
)

_KIND_ORDER = {
    "type": 0,
    "method": 1,
    "field": 2,
    "package": 3,
    "import": 4,
    "file": 5,
}
_CATEGORY_ALIASES = {
    "biome": "biomes",
    "block": "blocks_items",
    "blocks": "blocks_items",
    "item": "blocks_items",
    "items": "blocks_items",
    "tree": "trees",
    "world": "worldgen",
    "world_generation": "worldgen",
    "mod": "mod_init",
    "init": "mod_init",
    "registry": "registration",
    "event": "events",
}


def _base_type(value: str) -> str:
    value = re.sub(r"<.*>", "", value, flags=re.S)
    value = value.replace("...", "").replace("[]", "").strip()
    return value.split(".")[-1].strip()


def _relation_targets(
    simple_map: dict[str, list[JavaType]],
    name: str,
) -> JavaType | None:
    base = _base_type(name)
    matches = simple_map.get(base)
    if not matches:
        return None
    return matches[0]


def build_index(project: ProjectInfo, *, parser: JavaParser | None = None) -> ProjectIndex:
    """Parse every Java file in a project and resolve simple-name relationships."""
    parser = parser or JavaParser()
    files: list[JavaFile] = []
    warnings: list[str] = []
    for relative in project.java_files:
        try:
            files.append(
                parser.parse_path(
                    project.root / relative,
                    relative_to=project.root,
                )
            )
        except (ProjectError, OSError) as exc:
            warnings.append(f"Skipped {relative}: {exc}")

    all_types = tuple(item for file in files for item in file.types)
    simple_map: dict[str, list[JavaType]] = {}
    for item in all_types:
        simple_map.setdefault(item.name, []).append(item)
    for name, items in simple_map.items():
        if len(items) > 1:
            warnings.append(
                f"Type name {name} is declared {len(items)} times; relationships use the first."
            )

    relations: list[TypeRelation] = []
    seen: set[tuple[str, str, str, str]] = set()

    def add_relation(
        from_file: str,
        from_type: str,
        to_name: str,
        kind: str,
    ) -> None:
        target = _relation_targets(simple_map, to_name)
        key = (from_file, from_type, to_name, kind)
        if key in seen:
            return
        seen.add(key)
        relations.append(
            TypeRelation(
                from_file=from_file,
                from_type=from_type,
                to_name=to_name,
                kind=kind,
                to_file=target.file if target is not None else None,
            )
        )

    for file in files:
        for imported in (*file.imports, *file.static_imports):
            if imported.endswith("*"):
                continue
            simple = imported.rsplit(".", 1)[-1]
            if simple in simple_map:
                add_relation(file.path, "", simple, "imports")
        for item in file.types:
            for parent in item.extends:
                add_relation(file.path, item.qualified_name, parent, "extends")
            for interface in item.implements:
                add_relation(file.path, item.qualified_name, interface, "implements")

    return ProjectIndex(
        project=project,
        files=tuple(files),
        relations=tuple(relations),
        warnings=tuple(dict.fromkeys((*project.warnings, *warnings))),
    )


def _matches(haystack: str, tokens: list[str]) -> int:
    lowered = haystack.casefold()
    if not all(token in lowered for token in tokens):
        return 0
    return sum(lowered.count(token) for token in tokens)


def search_index(
    index: ProjectIndex,
    query: str,
    *,
    kind: str = "all",
    category: str | None = None,
    limit: int = 20,
) -> tuple[CodeSearchHit, ...]:
    """Search types, methods, fields, packages, imports, and files."""
    tokens = [item for item in re.split(r"\s+", query.strip().casefold()) if item]
    if not tokens:
        raise ProjectError("search query must not be empty")
    if kind not in {"all", *_KIND_ORDER}:
        raise ProjectError(f"unknown search kind: {kind}")
    if limit <= 0:
        raise ProjectError("search limit must be positive")
    if category is not None:
        category = _CATEGORY_ALIASES.get(category.casefold(), category.casefold())

    hits: list[CodeSearchHit] = []
    for file in index.files:
        file_categories = set(file.categories)
        if kind in {"all", "file"} and (category is None or category in file_categories):
            score = _matches(f"{file.path} {file.package}", tokens)
            if score:
                hits.append(
                    CodeSearchHit(
                        kind="file",
                        name=file.path,
                        file=file.path,
                        line=1,
                        detail=file.package,
                        score=score,
                        categories=file.categories,
                    )
                )
        if kind in {"all", "package"} and file.package and category is None:
            score = _matches(file.package, tokens)
            if score:
                hits.append(
                    CodeSearchHit(
                        kind="package",
                        name=file.package,
                        file=file.path,
                        line=1,
                        detail="package",
                        score=score,
                        categories=file.categories,
                    )
                )
        if kind in {"all", "import"} and category is None:
            for imported in (*file.imports, *file.static_imports):
                score = _matches(imported, tokens)
                if score:
                    hits.append(
                        CodeSearchHit(
                            kind="import",
                            name=imported,
                            file=file.path,
                            line=1,
                            detail="import",
                            score=score,
                            categories=file.categories,
                        )
                    )
        for item in file.types:
            categories = tuple(dict.fromkeys((*file.categories, *item.categories)))
            if category is not None and category not in categories:
                continue
            type_haystack = " ".join(
                (
                    item.name,
                    item.qualified_name,
                    item.kind,
                    " ".join(item.annotations),
                    " ".join(item.extends),
                    " ".join(item.implements),
                )
            )
            if kind in {"all", "type"}:
                score = _matches(type_haystack, tokens)
                if score:
                    detail = item.kind
                    if item.extends:
                        detail += " extends " + ", ".join(item.extends)
                    if item.implements:
                        detail += " implements " + ", ".join(item.implements)
                    hits.append(
                        CodeSearchHit(
                            kind="type",
                            name=item.qualified_name,
                            file=item.file,
                            line=item.line,
                            detail=detail,
                            score=score,
                            categories=categories,
                        )
                    )
            if kind in {"all", "method"}:
                for method in item.methods:
                    score = _matches(
                        " ".join(
                            (
                                method.name,
                                method.return_type,
                                " ".join(method.parameters),
                                " ".join(method.annotations),
                            )
                        ),
                        tokens,
                    )
                    if score:
                        hits.append(
                            CodeSearchHit(
                                kind="method",
                                name=f"{item.name}.{method.name}",
                                file=item.file,
                                line=method.line,
                                detail=(
                                    f"{method.return_type} ({', '.join(method.parameters)})"
                                    if method.return_type
                                    else "constructor"
                                ),
                                score=score,
                                categories=categories,
                            )
                        )
            if kind in {"all", "field"}:
                for field in item.fields:
                    score = _matches(
                        " ".join((field.name, field.type, " ".join(field.annotations))),
                        tokens,
                    )
                    if score:
                        hits.append(
                            CodeSearchHit(
                                kind="field",
                                name=f"{item.name}.{field.name}",
                                file=item.file,
                                line=field.line,
                                detail=field.type,
                                score=score,
                                categories=categories,
                            )
                        )

    hits.sort(
        key=lambda item: (
            -item.score,
            _KIND_ORDER.get(item.kind, 99),
            item.file,
            item.line,
            item.name,
        )
    )
    return tuple(hits[:limit])


def explain_target(
    index: ProjectIndex,
    *,
    file: str | None = None,
    type_name: str | None = None,
    symbol: str | None = None,
) -> tuple[JavaType | JavaFile, str]:
    """Resolve a file/type/symbol target for code explanation."""
    if file is not None:
        relative = file.replace("\\", "/").lstrip("./")
        for item in index.files:
            if item.path == relative:
                return item, "file"
        raise ProjectError(f"file is not part of the indexed project: {file}")
    if type_name is not None:
        item = index.find_type(type_name)
        if item is None:
            raise ProjectError(f"type not found in project index: {type_name}")
        return item, "type"
    if symbol is not None:
        needle = symbol.strip()
        if not needle:
            raise ProjectError("symbol must not be empty")
        for item in index.types:
            if item.name == needle or item.qualified_name == needle:
                return item, "type"
            for method in item.methods:
                if method.name == needle or f"{item.name}.{method.name}" == needle:
                    return item, "method"
            for field in item.fields:
                if field.name == needle or f"{item.name}.{field.name}" == needle:
                    return item, "field"
        raise ProjectError(f"symbol not found in project index: {symbol}")
    raise ProjectError("choose --file, --type, or --symbol")

