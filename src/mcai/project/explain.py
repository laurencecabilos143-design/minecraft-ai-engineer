"""Explain indexed Java targets and attach cited research when requested."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

from mcai.config import Settings
from mcai.errors import KnowledgeError, ProjectError
from mcai.knowledge.answer import ResearchAnswer
from mcai.knowledge.cli import build_research_service
from mcai.knowledge.store import KnowledgeStore

from .index import ProjectIndex, explain_target
from .models import Explanation, JavaFile, JavaMethod, JavaType, SymbolCheck


def _join(values: tuple[str, ...]) -> str:
    return ", ".join(f"`{value}`" for value in values) if values else "—"


def _render_type(item: JavaType, *, heading: str = "##") -> list[str]:
    lines = [
        f"{heading} {item.kind} `{item.qualified_name}`",
        "",
        f"- File: `{item.file}` (line {item.line})",
        f"- Package: `{item.package or '—'}`",
        f"- Modifiers: {_join(item.modifiers)}",
        f"- Annotations: {_join(item.annotations)}",
        f"- Extends: {_join(item.extends)}",
        f"- Implements: {_join(item.implements)}",
        f"- Categories: {_join(item.categories)}",
    ]
    if item.fields:
        lines.extend(("", "**Fields**", ""))
        for field in item.fields:
            lines.append(
                f"- `{field.type} {field.name}` (line {field.line})"
                + (f" — {_join(field.annotations)}" if field.annotations else "")
            )
    if item.methods:
        lines.extend(("", "**Methods**", ""))
        for method in item.methods:
            signature = (
                f"{method.return_type} {method.name}({', '.join(method.parameters)})"
                if method.return_type
                else f"{method.name}({', '.join(method.parameters)})"
            )
            lines.append(f"- `{signature}` (line {method.line})")
    if item.nested_types:
        lines.extend(("", f"**Nested types:** {_join(item.nested_types)}"))
    return lines


def _render_file(item: JavaFile) -> str:
    lines = [
        f"# Java file `{item.path}`",
        "",
        f"- Package: `{item.package or '—'}`",
        f"- Imports: {_join(item.imports)}",
        f"- Static imports: {_join(item.static_imports)}",
        f"- Categories: {_join(item.categories)}",
    ]
    for warning in item.warnings:
        lines.append(f"- Warning: {warning}")
    for type_item in item.types:
        lines.extend(("", *_render_type(type_item, heading="##")))
    return "\n".join(lines).strip() + "\n"


def _render_type_target(item: JavaType) -> str:
    return "\n".join(["# Java type", "", *_render_type(item)]).strip() + "\n"


def _render_method(item: JavaType, method: JavaMethod) -> str:
    signature = (
        f"{method.return_type} {method.name}({', '.join(method.parameters)})"
        if method.return_type
        else f"{method.name}({', '.join(method.parameters)})"
    )
    lines = [
        f"# Java method `{item.name}.{method.name}`",
        "",
        f"- File: `{item.file}` (line {method.line})",
        f"- Signature: `{signature}`",
        f"- Modifiers: {_join(method.modifiers)}",
        f"- Annotations: {_join(method.annotations)}",
        f"- Constructor: {method.constructor}",
    ]
    lines.extend(("", *_render_type(item, heading="##")))
    return "\n".join(lines).strip() + "\n"


def _symbol_kind(index: ProjectIndex, symbol: str) -> tuple[JavaType, str]:
    for item in index.types:
        if item.name == symbol or item.qualified_name == symbol:
            return item, "type"
        for method in item.methods:
            if method.name == symbol or f"{item.name}.{method.name}" == symbol:
                return item, "method"
        for field in item.fields:
            if field.name == symbol or f"{item.name}.{field.name}" == symbol:
                return item, "field"
    raise ProjectError(f"symbol not found in project index: {symbol}")


def build_explanation(
    index: ProjectIndex,
    *,
    file: str | None = None,
    type_name: str | None = None,
    symbol: str | None = None,
) -> Explanation:
    target, kind = explain_target(index, file=file, type_name=type_name, symbol=symbol)
    if kind == "file":
        assert isinstance(target, JavaFile)
        return Explanation(
            title=target.path,
            kind="file",
            file=target.path,
            line=1,
            markdown=_render_file(target),
            data=target.to_dict(),
        )
    assert isinstance(target, JavaType)
    if kind == "type":
        return Explanation(
            title=target.qualified_name,
            kind="type",
            file=target.file,
            line=target.line,
            markdown=_render_type_target(target),
            data=target.to_dict(),
        )
    symbol_name = symbol or type_name or ""
    resolved, resolved_kind = _symbol_kind(index, symbol_name)
    if resolved_kind == "method":
        method = next(
            item
            for item in resolved.methods
            if item.name == symbol_name or f"{resolved.name}.{item.name}" == symbol_name
        )
        return Explanation(
            title=f"{resolved.name}.{method.name}",
            kind="method",
            file=resolved.file,
            line=method.line,
            markdown=_render_method(resolved, method),
            data={"type": resolved.to_dict(), "method": method.to_dict()},
        )
    if resolved_kind == "field":
        field = next(
            item
            for item in resolved.fields
            if item.name == symbol_name or f"{resolved.name}.{item.name}" == symbol_name
        )
        return Explanation(
            title=f"{resolved.name}.{field.name}",
            kind="field",
            file=resolved.file,
            line=field.line,
            markdown=(
                f"# Java field `{resolved.name}.{field.name}`\n\n"
                f"- File: `{resolved.file}` (line {field.line})\n"
                f"- Type: `{field.type}`\n"
                f"- Modifiers: {_join(field.modifiers)}\n"
                f"- Annotations: {_join(field.annotations)}\n"
            ),
            data={"type": resolved.to_dict(), "field": field.to_dict()},
        )
    return Explanation(
        title=resolved.qualified_name,
        kind="type",
        file=resolved.file,
        line=resolved.line,
        markdown=_render_type_target(resolved),
        data=resolved.to_dict(),
    )


def _research_target(
    index: ProjectIndex,
    *,
    file: str | None,
    type_name: str | None,
    symbol: str | None,
) -> tuple[JavaType | JavaFile, str]:
    target, kind = explain_target(index, file=file, type_name=type_name, symbol=symbol)
    if kind == "file":
        assert isinstance(target, JavaFile)
        if not target.types:
            raise ProjectError("file contains no indexed Java type")
        return target.types[0], "type"
    assert isinstance(target, JavaType)
    return target, kind


def _research_query(index: ProjectIndex, target: JavaType | JavaFile) -> str:
    parts: list[str] = []
    if isinstance(target, JavaFile):
        parts.extend((target.package, *target.imports[:8]))
    else:
        parts.extend((target.name, *target.annotations, *target.extends, *target.implements))
        parts.extend(method.name for method in target.methods[:6])
        for file in index.files:
            if file.path == target.file:
                parts.extend(file.imports[:8])
                break
    seen: set[str] = set()
    words: list[str] = []
    for part in parts:
        for word in re.split(r"[^A-Za-z0-9_$.]+", part):
            if word and word not in seen:
                seen.add(word)
                words.append(word)
    return " ".join(words[:24])


def _verify_symbols(target: JavaType, answer: ResearchAnswer) -> tuple[SymbolCheck, ...]:
    names: list[tuple[str, str]] = [("type", target.name)]
    names.extend(("method", method.name) for method in target.methods)
    names.extend(("field", field.name) for field in target.fields)
    checks: list[SymbolCheck] = []
    seen: set[str] = set()
    for kind, name in names:
        if not name or name in seen:
            continue
        seen.add(name)
        pattern = re.compile(rf"\b{re.escape(name)}\b")
        sources = tuple(
            dict.fromkeys(
                result.url for result in answer.results if pattern.search(result.text)
            )
        )
        checks.append(
            SymbolCheck(name=name, kind=kind, confirmed=bool(sources), sources=sources)
        )
    return tuple(checks)


def research_explanation(
    index: ProjectIndex,
    explanation: Explanation,
    *,
    settings: Settings,
    db_path: str | Path,
    limit: int = 6,
) -> tuple[Explanation, tuple[str, ...]]:
    """Attach deterministic cited research and symbol confirmation checks."""
    path = Path(db_path)
    if not path.exists():
        return explanation, (
            "Knowledge database not found; run `mcai knowledge bootstrap` or pass --db.",
        )
    target, kind = _research_target(
        index,
        file=explanation.file if explanation.kind == "file" else None,
        type_name=explanation.title if explanation.kind == "type" else None,
        symbol=explanation.title if explanation.kind in {"method", "field"} else None,
    )
    if isinstance(target, JavaFile):
        research_target: JavaType | JavaFile = target
    else:
        research_target = target
    project = index.project
    version = project.minecraft_version if project.minecraft_version != "unknown" else "general"
    loader = project.loader.value if project.loader.value != "general" else "general"
    query = _research_query(index, research_target)
    if not query:
        return explanation, ("No Java symbols were available to build a research query.",)
    try:
        store = KnowledgeStore(path)
    except (KnowledgeError, OSError, sqlite3.Error) as exc:
        return explanation, (f"Could not open the knowledge database: {exc}",)
    try:
        service = build_research_service(store, settings)
        answer = service.research(
            query,
            minecraft_version=version,
            loader=loader,
            limit=limit,
            hybrid=True,
        )
    except (KnowledgeError, ValueError, OSError, sqlite3.Error) as exc:
        return explanation, (f"Research lookup failed: {exc}",)
    finally:
        store.close()

    checks = _verify_symbols(target, answer) if isinstance(target, JavaType) else ()
    research_data: dict[str, Any] = {
        "query": query,
        "answer": answer.answer,
        "citations": [citation.to_dict() for citation in answer.citations],
        "warnings": list(answer.warnings),
        "coverage": answer.coverage,
        "missing_concepts": list(answer.missing_concepts),
    }
    markdown = explanation.markdown.rstrip()
    markdown += "\n\n## Related research\n\n" + answer.answer.strip() + "\n"
    if checks:
        markdown += "\n### Symbol checks\n\n"
        markdown += "| Symbol | Kind | Seen in cited sources |\n|---|---|---|\n"
        for check in checks:
            markdown += (
                f"| `{check.name}` | {check.kind} | "
                f"{'yes' if check.confirmed else 'not confirmed'} |\n"
            )
    updated = Explanation(
        title=explanation.title,
        kind=explanation.kind,
        file=explanation.file,
        line=explanation.line,
        markdown=markdown,
        data=explanation.data,
        research=research_data,
        symbol_checks=checks,
        warnings=(*explanation.warnings, *answer.warnings),
    )
    return updated, ()
