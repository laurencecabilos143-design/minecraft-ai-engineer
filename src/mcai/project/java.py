"""A lightweight, dependency-free Java structure parser.

This is intentionally a structural parser, not a full Java compiler front end. It
masks comments and literals, tracks braces, and extracts package/import declarations,
types, fields, and methods with line numbers. It is designed for navigation and safe
planning; compilation remains the source of truth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mcai.errors import ProjectError

from .models import JavaField, JavaFile, JavaMethod, JavaType

_MODIFIERS = frozenset(
    {
        "public",
        "protected",
        "private",
        "abstract",
        "static",
        "final",
        "sealed",
        "non-sealed",
        "strictfp",
        "default",
        "synchronized",
        "native",
        "transient",
        "volatile",
    }
)

_IDENT = r"[A-Za-z_$][\w$]*"
_ANNOTATION = rf"@(?!interface\b){_IDENT}(?:\.{_IDENT})*(?:\s*\((?:[^()]|\([^()]*\))*\))?"
_TYPE_RE = re.compile(
    rf"(?P<annotations>(?:\s*{_ANNOTATION}\s*)*)\s*"
    r"(?P<modifiers>(?:(?:public|protected|private|abstract|final|sealed|non-sealed|"
    r"static|strictfp)\s+)*)"
    r"(?P<kind>@interface|class|interface|enum|record)\s+"
    rf"(?P<name>{_IDENT})"
)
_PACKAGE_RE = re.compile(r"(?m)^\s*package\s+([A-Za-z_$][\w$.]*)\s*;")
_IMPORT_RE = re.compile(
    r"(?m)^\s*import\s+(static\s+)?([A-Za-z_$][\w$.*]*)\s*;"
)
_ANNOTATION_RE = re.compile(rf"@(?!interface\b)({_IDENT}(?:\.{_IDENT})*)")
_CONTROL_WORDS = frozenset(
    {"if", "for", "while", "switch", "catch", "synchronized", "try", "assert"}
)

_CATEGORY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "mod_init",
        (
            r"@Mod\b",
            r"\bDeferredRegister\b",
            r"\bRegisterEvent\b",
            r"\bIEventBus\b",
            r"\bmodEventBus\b",
        ),
    ),
    (
        "blocks_items",
        (
            r"\bBlock\b",
            r"\bItem\b",
            r"\bBlockItem\b",
            r"\bDeferredBlock\b",
            r"\bDeferredItem\b",
            r"\bBlockBehaviour\b",
        ),
    ),
    (
        "biomes",
        (
            r"\bBiome\b",
            r"\bBiomeModifier\b",
            r"\bBiomeSource\b",
            r"\bBiomeGenerationSettings\b",
        ),
    ),
    (
        "worldgen",
        (
            r"\bFeature\b",
            r"\bConfiguredFeature\b",
            r"\bPlacedFeature\b",
            r"\bChunkGenerator\b",
            r"\bNoiseGeneratorSettings\b",
            r"\bWorldGenRegion\b",
        ),
    ),
    (
        "trees",
        (
            r"\bTreeFeature\b",
            r"\bTreeConfiguration\b",
            r"\bTrunkPlacer\b",
            r"\bFoliagePlacer\b",
            r"\bTreeDecorator\b",
            r"\bTreeGrower\b",
        ),
    ),
    (
        "registration",
        (
            r"\bRegistry\b",
            r"\bDeferredRegister\b",
            r"\bRegisterEvent\b",
            r"\bRegistryObject\b",
        ),
    ),
    (
        "events",
        (
            r"@SubscribeEvent\b",
            r"\bEvent\b",
            r"\bIEventBus\b",
            r"\bEventBusSubscriber\b",
        ),
    ),
)


def classify_java_text(text: str) -> tuple[str, ...]:
    """Return broad Minecraft-oriented categories found in Java source text."""
    categories: list[str] = []
    for name, patterns in _CATEGORY_PATTERNS:
        if any(re.search(pattern, text) for pattern in patterns):
            categories.append(name)
    return tuple(categories)


def mask_java(source: str) -> str:
    """Replace comments and literals with spaces while preserving newlines."""
    chars = list(source)
    i = 0
    length = len(source)
    while i < length:
        if source.startswith("//", i):
            while i < length and source[i] != "\n":
                chars[i] = " "
                i += 1
            continue
        if source.startswith("/*", i):
            chars[i] = chars[i + 1] = " "
            i += 2
            while i < length and not source.startswith("*/", i):
                if source[i] != "\n":
                    chars[i] = " "
                i += 1
            if i < length:
                chars[i] = chars[i + 1] = " "
                i += 2
            continue
        if source.startswith('"""', i):
            chars[i] = chars[i + 1] = chars[i + 2] = " "
            i += 3
            while i < length and not source.startswith('"""', i):
                if source[i] != "\n":
                    chars[i] = " "
                i += 1
            if i < length:
                chars[i] = chars[i + 1] = chars[i + 2] = " "
                i += 3
            continue
        if source[i] in {'"', "'"}:
            quote = source[i]
            chars[i] = " "
            i += 1
            while i < length:
                if source[i] == "\\":
                    chars[i] = " "
                    if i + 1 < length and source[i + 1] != "\n":
                        chars[i + 1] = " "
                    i += 2
                    continue
                if source[i] == quote:
                    chars[i] = " "
                    i += 1
                    break
                if source[i] != "\n":
                    chars[i] = " "
                i += 1
            continue
        i += 1
    return "".join(chars)


def _line_of(text: str, position: int) -> int:
    return text.count("\n", 0, max(0, position)) + 1


def _brace_depth(mask: str, position: int) -> int:
    return mask.count("{", 0, position) - mask.count("}", 0, position)


def _matching(mask: str, start: int, opening: str, closing: str) -> int | None:
    if start < 0 or start >= len(mask) or mask[start] != opening:
        return None
    depth = 0
    for index in range(start, len(mask)):
        char = mask[index]
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_top_level(text: str, separator: str = ",") -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    for index, char in enumerate(text):
        if char in "<([{":
            depth += 1
        elif char in ">)]}":
            depth = max(0, depth - 1)
        elif char == separator and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return [part for part in parts if part]


def _top_level_index(text: str, needle: str) -> int | None:
    depth = 0
    for index, char in enumerate(text):
        if char in "<([{":
            depth += 1
        elif char in ">)]}":
            depth = max(0, depth - 1)
        elif char == needle and depth == 0:
            return index
    return None


def _annotations(text: str) -> tuple[str, ...]:
    return tuple(_ANNOTATION_RE.findall(text))


def _strip_annotations(text: str) -> str:
    return re.sub(_ANNOTATION, " ", text)


def _leading_modifiers(text: str) -> tuple[tuple[str, ...], str]:
    tokens = text.split()
    modifiers: list[str] = []
    while tokens and tokens[0] in _MODIFIERS:
        modifiers.append(tokens.pop(0))
    return tuple(modifiers), " ".join(tokens)


def _supertypes(header: str, kind: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    extends: list[str] = []
    implements: list[str] = []
    for keyword, target in (("extends", extends), ("implements", implements)):
        match = re.search(
            rf"\b{keyword}\b\s+(.*?)(?=\b(?:implements|permits)\b|$)",
            header,
            re.S,
        )
        if match:
            target.extend(_split_top_level(match.group(1)))
    if kind == "interface" and implements:
        extends.extend(implements)
        implements = []
    return tuple(extends), tuple(implements)


def _find_type_body(mask: str, start: int, end: int) -> int | None:
    for index in range(start, end):
        if mask[index] == "{":
            return index
        if mask[index] == ";":
            return None
    return None


def _looks_like_method(header: str, type_name: str) -> bool:
    clean = _strip_annotations(header).strip()
    open_index = clean.find("(")
    if open_index < 0:
        return False
    if _top_level_index(clean[:open_index], "=") is not None:
        return False
    close_index = _matching(clean, open_index, "(", ")")
    if close_index is None:
        return False
    after = clean[close_index + 1 :].strip()
    if after and not after.startswith("throws"):
        return False
    before = clean[:open_index].strip()
    if not before:
        return False
    _, rest = _leading_modifiers(before)
    tokens = rest.split()
    if not tokens:
        return False
    name = tokens[-1]
    return bool(re.fullmatch(_IDENT, name)) and name not in _CONTROL_WORDS


def _parse_method(
    header: str,
    source: str,
    absolute_start: int,
    type_name: str,
    end_line: int,
) -> JavaMethod | None:
    clean = _strip_annotations(header).strip()
    open_index = clean.find("(")
    if open_index < 0:
        return None
    close_index = _matching(clean, open_index, "(", ")")
    if close_index is None:
        return None
    before = clean[:open_index].strip()
    modifiers, rest = _leading_modifiers(before)
    tokens = rest.split()
    if not tokens:
        return None
    name = tokens[-1]
    if not re.fullmatch(_IDENT, name) or name in _CONTROL_WORDS:
        return None
    return_type = " ".join(tokens[:-1]).strip()
    constructor = not return_type and name == type_name
    if not return_type and not constructor:
        return None
    params_text = clean[open_index + 1 : close_index].strip()
    params = tuple(_split_top_level(params_text)) if params_text else ()
    return JavaMethod(
        name=name,
        return_type=return_type,
        parameters=params,
        line=_line_of(source, absolute_start),
        end_line=end_line,
        modifiers=modifiers,
        annotations=_annotations(header),
        constructor=constructor,
    )


def _parse_fields(
    header: str,
    source: str,
    absolute_start: int,
) -> tuple[JavaField, ...]:
    clean = _strip_annotations(header).strip()
    if not clean or "(" in clean.split("=", 1)[0]:
        return ()
    modifiers, rest = _leading_modifiers(clean)
    equals = _top_level_index(rest, "=")
    if equals is not None:
        rest = rest[:equals].strip()
    if not rest:
        return ()
    match = re.match(
        rf"(?P<type>.+?)\s+(?P<names>{_IDENT}(?:\s*\[\s*\])?"
        rf"(?:\s*,\s*{_IDENT}(?:\s*\[\s*\])?)*)$",
        rest,
        re.S,
    )
    if not match:
        return ()
    field_type = match.group("type").strip()
    names = [
        re.sub(r"\s*\[\s*\]", "[]", item.strip())
        for item in _split_top_level(match.group("names"))
    ]
    return tuple(
        JavaField(
            name=name,
            type=field_type,
            line=_line_of(source, absolute_start),
            modifiers=modifiers,
            annotations=_annotations(header),
        )
        for name in names
        if name
    )


@dataclass(frozen=True)
class _MemberResult:
    fields: tuple[JavaField, ...]
    methods: tuple[JavaMethod, ...]
    nested: tuple[JavaType, ...]


class JavaParser:
    """Extract packages, imports, types, fields, methods, and relationships."""

    def parse_path(self, path: str | Path, *, relative_to: str | Path | None = None) -> JavaFile:
        file_path = Path(path)
        try:
            source = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ProjectError(f"Java file is not UTF-8 text: {file_path}") from exc
        except OSError as exc:
            raise ProjectError(f"cannot read Java file {file_path}: {exc}") from exc
        relative = (
            file_path.relative_to(Path(relative_to)).as_posix()
            if relative_to is not None
            else file_path.as_posix()
        )
        return self.parse_source(source, relative)

    def parse_source(self, source: str, path: str = "<memory>") -> JavaFile:
        mask = mask_java(source)
        warnings: list[str] = []
        package_match = _PACKAGE_RE.search(mask)
        package = package_match.group(1) if package_match else ""
        if not package:
            warnings.append("No package declaration found.")
        imports: list[str] = []
        static_imports: list[str] = []
        for match in _IMPORT_RE.finditer(mask):
            target = match.group(2)
            if match.group(1):
                static_imports.append(target)
            else:
                imports.append(target)
        if mask.count("{") != mask.count("}"):
            warnings.append("Unbalanced braces detected; parse may be incomplete.")

        types: list[JavaType] = []
        for match in _TYPE_RE.finditer(mask):
            if _brace_depth(mask, match.start()) != 0:
                continue
            parsed = self._parse_type(mask, source, match, path, package, None, 0)
            if parsed is None:
                continue
            type_item, nested = parsed
            types.append(type_item)
            types.extend(nested)
        if not types:
            warnings.append("No Java type declarations found.")
        return JavaFile(
            path=path.replace("\\", "/"),
            package=package,
            imports=tuple(imports),
            static_imports=tuple(static_imports),
            types=tuple(types),
            categories=classify_java_text(source),
            warnings=tuple(warnings),
        )

    def _parse_type(
        self,
        mask: str,
        source: str,
        match: re.Match[str],
        file: str,
        package: str,
        parent: str | None,
        offset: int,
    ) -> tuple[JavaType, tuple[JavaType, ...]] | None:
        absolute_start = offset + match.start()
        body_start = _find_type_body(mask, offset + match.end(), len(mask))
        if body_start is None:
            return None
        body_end = _matching(mask, body_start, "{", "}")
        if body_end is None:
            body_end = len(mask) - 1
        name = match.group("name")
        kind = match.group("kind")
        header = mask[offset + match.end() : body_start]
        extends, implements = _supertypes(header, kind)
        parent_name = f"{parent}.{name}" if parent else name
        members = self._parse_members(
            mask,
            source,
            body_start,
            body_end,
            type_name=name,
            file=file,
            package=package,
            parent=parent_name,
        )
        type_item = JavaType(
            name=name,
            kind=kind,
            package=package,
            file=file.replace("\\", "/"),
            line=_line_of(source, offset + match.start("kind")),
            end_line=_line_of(source, body_end),
            parent=parent,
            modifiers=tuple(match.group("modifiers").split()),
            annotations=_annotations(match.group("annotations")),
            extends=extends,
            implements=implements,
            fields=members.fields,
            methods=members.methods,
            nested_types=tuple(item.name for item in members.nested),
            categories=classify_java_text(source[absolute_start : body_end + 1]),
        )
        return type_item, members.nested

    def _parse_members(
        self,
        mask: str,
        source: str,
        body_start: int,
        body_end: int,
        *,
        type_name: str,
        file: str,
        package: str,
        parent: str,
    ) -> _MemberResult:
        fields: list[JavaField] = []
        methods: list[JavaMethod] = []
        nested: list[JavaType] = []
        segment_start = body_start + 1
        index = segment_start
        while index < body_end:
            char = mask[index]
            if char == "{":
                header = mask[segment_start:index].strip()
                type_match = _TYPE_RE.search(header)
                if type_match is not None:
                    parsed = self._parse_type(
                        mask,
                        source,
                        type_match,
                        file,
                        package,
                        parent,
                        segment_start,
                    )
                    if parsed is not None:
                        type_item, children = parsed
                        nested.append(type_item)
                        nested.extend(children)
                    close = _matching(mask, index, "{", "}")
                    index = (close + 1) if close is not None else index + 1
                    segment_start = index
                    continue
                if _looks_like_method(header, type_name):
                    close = _matching(mask, index, "{", "}")
                    end_line = _line_of(source, close if close is not None else index)
                    method = _parse_method(
                        header,
                        source,
                        segment_start,
                        type_name,
                        end_line,
                    )
                    if method is not None:
                        methods.append(method)
                    index = (close + 1) if close is not None else index + 1
                    segment_start = index
                    continue
                close = _matching(mask, index, "{", "}")
                index = (close + 1) if close is not None else index + 1
                continue
            if char == ";":
                header = mask[segment_start:index].strip()
                if _looks_like_method(header, type_name):
                    method = _parse_method(
                        header,
                        source,
                        segment_start,
                        type_name,
                        _line_of(source, index),
                    )
                    if method is not None:
                        methods.append(method)
                else:
                    fields.extend(_parse_fields(header, source, segment_start))
                segment_start = index + 1
            elif char == "}":
                break
            index += 1
        return _MemberResult(tuple(fields), tuple(methods), tuple(nested))
