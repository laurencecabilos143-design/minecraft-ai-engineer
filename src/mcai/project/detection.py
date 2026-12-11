"""Detect Gradle/Java projects and read Minecraft mod metadata."""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path
from typing import Iterable

from mcai.errors import ProjectError
from mcai.knowledge.models import Loader

from .models import (
    GradleDependency,
    GradleFile,
    ModDependency,
    ModMetadata,
    ProjectInfo,
)

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".gradle",
        ".idea",
        ".vscode",
        ".mcai",
        "build",
        "out",
        "run",
        "target",
        "node_modules",
        "workspaces",
    }
)
_GRADLE_NAMES = frozenset(
    {
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "gradle.properties",
        "libs.versions.toml",
    }
)
_MAX_TEXT_BYTES = 2_000_000

_DEPENDENCY_RE = re.compile(
    r"\b(?P<config>implementation|api|compileOnly|runtimeOnly|annotationProcessor|"
    r"testImplementation|testCompileOnly|testRuntimeOnly|modImplementation|"
    r"modCompileOnly|modRuntimeOnly|minecraft)\s*(?:\(\s*)?['\"](?P<coord>[^'\"]+)['\"]"
)
_PROJECT_DEP_RE = re.compile(
    r"\b(?P<config>implementation|api|compileOnly|runtimeOnly|testImplementation|"
    r"modImplementation)\s*(?:\(\s*)?project\(\s*['\"](?P<path>[^'\"]+)['\"]\s*\)"
)
_MINECRAFT_PROP_RE = re.compile(
    r"(?i)\b(?P<key>minecraft_version|minecraftVersion|mc_version)\b\s*[=:]\s*['\"]?"
    r"(?P<value>\d+\.\d+(?:\.\d+|\.x)?)['\"]?"
)
_NEOFORGE_PROP_RE = re.compile(
    r"(?i)\b(?P<key>neo_version|neoforge_version|neoForgeVersion)\b\s*[=:]\s*"
    r"['\"]?(?P<value>[^'\"\s,)]+)['\"]?"
)
_FORGE_PROP_RE = re.compile(
    r"(?i)\b(?P<key>forge_version|forgeVersion)\b\s*[=:]\s*"
    r"['\"]?(?P<value>[^'\"\s,)]+)['\"]?"
)
_MINECRAFT_BLOCK_RE = re.compile(
    r"(?is)\bminecraft\s*\{[^}]*\bversion\s*=\s*['\"](?P<value>[^'\"]+)['\"]"
)
_NEOFORGE_BLOCK_RE = re.compile(
    r"(?is)\bneoForge\s*\{[^}]*\bversion\s*=\s*['\"](?P<value>[^'\"]+)['\"]"
)
_SETTINGS_NAME_RE = re.compile(
    r"(?m)^\s*rootProject\.name\s*=\s*['\"](?P<value>[^'\"]+)['\"]"
)


def _read_text(path: Path) -> str:
    try:
        if path.stat().st_size > _MAX_TEXT_BYTES:
            raise ProjectError(f"file is too large to inspect: {path}")
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ProjectError(f"cannot read {path}: {exc}") from exc


def _iter_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            name for name in dirnames if name not in _SKIP_DIRS and not name.startswith(".")
        ]
        for name in filenames:
            yield Path(dirpath) / name


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _find_gradle_files(root: Path) -> tuple[GradleFile, ...]:
    files: list[GradleFile] = []
    for dirpath, dirnames, filenames in os.walk(root):
        relative_dir = Path(dirpath).relative_to(root)
        depth = len(relative_dir.parts)
        if depth > 2:
            dirnames[:] = []
            continue
        dirnames[:] = [
            name for name in dirnames if name not in _SKIP_DIRS and not name.startswith(".")
        ]
        for name in filenames:
            if name not in _GRADLE_NAMES:
                continue
            path = Path(dirpath) / name
            kind = "properties" if name == "gradle.properties" else "version_catalog"
            if name.startswith("build"):
                kind = "build"
            elif name.startswith("settings"):
                kind = "settings"
            files.append(
                GradleFile(
                    path=_relative(root, path),
                    kind=kind,
                    content=_read_text(path),
                )
            )
    return tuple(sorted(files, key=lambda item: item.path))


def _find_metadata_files(root: Path) -> tuple[Path, ...]:
    wanted = {"mods.toml", "neoforge.mods.toml", "fabric.mod.json"}
    found: list[Path] = []
    for path in _iter_files(root):
        if path.name in wanted:
            found.append(path)
    return tuple(sorted(found, key=lambda item: item.as_posix()))


def _parse_properties(text: str) -> dict[str, str]:
    properties: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("!"):
            continue
        separator = "=" if "=" in stripped else ":" if ":" in stripped else None
        if separator is None:
            continue
        key, value = stripped.split(separator, 1)
        properties[key.strip()] = value.strip().strip("'\"")
    return properties


def _property(properties: dict[str, str], *names: str) -> str:
    wanted = {name.lower().replace("_", "").replace("-", "") for name in names}
    for key, value in properties.items():
        normalized = key.lower().replace("_", "").replace("-", "")
        if normalized in wanted and value:
            return value
    return ""


def _resolve_placeholders(value: str, properties: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        return properties.get(match.group(1), match.group(0))

    return re.sub(r"\$\{([^}]+)\}", replace, value)


def _neoforge_to_minecraft(version: str) -> str:
    match = re.match(r"^(\d+)\.(\d+)", version)
    if not match:
        return ""
    major, minor = match.group(1), match.group(2)
    if minor == "0":
        return f"1.{major}"
    return f"1.{major}.{minor}"


def _loader_from_text(text: str) -> tuple[Loader, list[str]]:
    lower = text.lower()
    has_neoforge = "neoforge" in lower or "net.neoforged" in lower or "moddev" in lower
    has_forge = "net.minecraftforge" in lower or "minecraftforge" in lower
    has_fabric = "fabric" in lower
    warnings: list[str] = []
    if has_neoforge and has_forge:
        warnings.append(
            "Both Forge and NeoForge markers were found; treating the project as NeoForge."
        )
    if has_neoforge:
        return Loader.NEOFORGE, warnings
    if has_forge:
        return Loader.FORGE, warnings
    if has_fabric:
        return Loader.FABRIC, warnings
    return Loader.GENERAL, warnings


def _detect_versions(
    gradle_files: tuple[GradleFile, ...],
) -> tuple[Loader, str, str, list[str]]:
    combined = "\n".join(item.content for item in gradle_files)
    properties: dict[str, str] = {}
    for item in gradle_files:
        if item.kind == "properties":
            properties.update(_parse_properties(item.content))

    loader, warnings = _loader_from_text(combined)
    minecraft_version = _property(
        properties, "minecraft_version", "minecraftVersion", "mc_version"
    )
    loader_version = ""
    forge_version = _property(properties, "forge_version", "forgeVersion")
    neo_version = _property(
        properties, "neo_version", "neoforge_version", "neoForgeVersion"
    )

    neo_coordinate = re.search(
        r"net\.neoforged:neoforge:([^'\"\s,)]+)", combined
    )
    forge_coordinate = re.search(
        r"net\.minecraftforge:forge:([^'\"\s,)]+)", combined
    )
    if neo_coordinate:
        loader = Loader.NEOFORGE
        loader_version = _resolve_placeholders(neo_coordinate.group(1), properties)
        if "${" in loader_version:
            loader_version = ""
        if not minecraft_version:
            minecraft_version = _neoforge_to_minecraft(loader_version)
    if forge_coordinate:
        if loader is Loader.NEOFORGE:
            warnings.append(
                "Both NeoForge and Forge coordinates were found; NeoForge takes precedence."
            )
        else:
            loader = Loader.FORGE
        coordinate_version = _resolve_placeholders(
            forge_coordinate.group(1), properties
        )
        if "${" in coordinate_version:
            coordinate_version = ""
        if coordinate_version and "-" in coordinate_version:
            minecraft_version = minecraft_version or coordinate_version.split("-", 1)[0]
            loader_version = coordinate_version.split("-", 1)[1]
        elif coordinate_version:
            loader_version = coordinate_version

    if neo_version:
        loader = Loader.NEOFORGE
        loader_version = loader_version or neo_version
        if not minecraft_version:
            minecraft_version = _neoforge_to_minecraft(neo_version)
    if forge_version:
        loader = Loader.FORGE if loader is Loader.GENERAL else loader
        if "-" in forge_version and not minecraft_version:
            minecraft_version, forge_version = forge_version.split("-", 1)
        loader_version = loader_version or forge_version

    for regex, target in (
        (_MINECRAFT_PROP_RE, "minecraft"),
        (_NEOFORGE_PROP_RE, "neoforge"),
        (_FORGE_PROP_RE, "forge"),
        (_MINECRAFT_BLOCK_RE, "minecraft"),
        (_NEOFORGE_BLOCK_RE, "neoforge"),
    ):
        match = regex.search(combined)
        if not match:
            continue
        value = match.group("value")
        if target == "minecraft":
            if "-" in value and re.match(r"^\d+\.\d+", value):
                base, suffix = value.split("-", 1)
                if not minecraft_version:
                    minecraft_version = base
                if loader in {Loader.FORGE, Loader.NEOFORGE} and not loader_version:
                    loader_version = suffix
            elif not minecraft_version:
                minecraft_version = value
        elif target == "neoforge":
            loader = Loader.NEOFORGE
            loader_version = loader_version or value
            if not minecraft_version:
                minecraft_version = _neoforge_to_minecraft(value)
        elif target == "forge":
            loader = Loader.FORGE if loader is Loader.GENERAL else loader
            loader_version = loader_version or value

    if not minecraft_version:
        warnings.append("Could not determine the Minecraft version from Gradle files.")
    if not loader_version:
        warnings.append("Could not determine the loader version from Gradle files.")
    return loader, minecraft_version or "unknown", loader_version, warnings


def _parse_dependencies(gradle_files: tuple[GradleFile, ...]) -> tuple[GradleDependency, ...]:
    properties: dict[str, str] = {}
    for item in gradle_files:
        if item.kind == "properties":
            properties.update(_parse_properties(item.content))
    dependencies: list[GradleDependency] = []
    seen: set[tuple[str, str]] = set()
    for item in gradle_files:
        for match in _DEPENDENCY_RE.finditer(item.content):
            coordinate = _resolve_placeholders(match.group("coord").strip(), properties)
            key = (match.group("config"), coordinate)
            if key in seen:
                continue
            seen.add(key)
            dependencies.append(GradleDependency.parse(*key))
        for match in _PROJECT_DEP_RE.finditer(item.content):
            coordinate = f"project({match.group('path')})"
            key = (match.group("config"), coordinate)
            if key in seen:
                continue
            seen.add(key)
            dependencies.append(GradleDependency.parse(*key))
    return tuple(dependencies)


def _version_catalog_dependencies(root: Path) -> tuple[GradleDependency, ...]:
    path = root / "gradle" / "libs.versions.toml"
    if not path.is_file():
        return ()
    try:
        data = tomllib.loads(_read_text(path))
    except (tomllib.TOMLDecodeError, ProjectError):
        return ()
    versions = data.get("versions", {}) if isinstance(data.get("versions"), dict) else {}
    libraries = data.get("libraries", {})
    if not isinstance(libraries, dict):
        return ()
    dependencies: list[GradleDependency] = []
    for alias, entry in libraries.items():
        if not isinstance(entry, dict):
            continue
        module = entry.get("module")
        if not module:
            group = entry.get("group", "")
            name = entry.get("name", alias)
            module = f"{group}:{name}" if group else ""
        if not isinstance(module, str) or not module:
            continue
        version = entry.get("version", "")
        if isinstance(version, dict):
            version = version.get("ref", "")
            version = versions.get(version, "") if isinstance(versions, dict) else ""
        if version:
            module = f"{module}:{version}"
        dependencies.append(GradleDependency.parse("version-catalog", module))
    return tuple(dependencies)


def _metadata_from_toml(path: Path, root: Path) -> tuple[ModMetadata, ...]:
    try:
        data = tomllib.loads(_read_text(path))
    except (tomllib.TOMLDecodeError, ProjectError):
        return ()
    mods = data.get("mods", [])
    if not isinstance(mods, list):
        return ()
    dependency_data = data.get("dependencies", {})
    dependencies: list[ModDependency] = []
    if isinstance(dependency_data, dict):
        for mod_id, entries in dependency_data.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                dependencies.append(
                    ModDependency(
                        mod_id=str(entry.get("modId", mod_id)),
                        kind=str(entry.get("type", "mandatory" if entry.get("mandatory") else "")),
                        version_range=str(entry.get("versionRange", "")),
                        ordering=str(entry.get("ordering", "")),
                        side=str(entry.get("side", "")),
                    )
                )
    result: list[ModMetadata] = []
    for item in mods:
        if not isinstance(item, dict):
            continue
        mod_id = str(item.get("modId", item.get("modid", ""))).strip()
        if not mod_id:
            continue
        result.append(
            ModMetadata(
                path=_relative(root, path),
                mod_id=mod_id,
                name=str(item.get("displayName", "")),
                version=str(item.get("version", "")),
                loader_version=str(item.get("loaderVersion", "")),
                description=str(item.get("description", "")),
                dependencies=tuple(dependencies),
            )
        )
    return tuple(result)


def _metadata_from_json(path: Path, root: Path) -> tuple[ModMetadata, ...]:
    try:
        data = json.loads(_read_text(path))
    except (json.JSONDecodeError, ProjectError):
        return ()
    if not isinstance(data, dict):
        return ()
    mod_id = str(data.get("id", "")).strip()
    if not mod_id:
        return ()
    depends = data.get("depends", {})
    dependencies = (
        tuple(
            ModDependency(mod_id=str(key), version_range=str(value))
            for key, value in depends.items()
        )
        if isinstance(depends, dict)
        else ()
    )
    return (
        ModMetadata(
            path=_relative(root, path),
            mod_id=mod_id,
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            dependencies=dependencies,
        ),
    )


def _read_mod_metadata(root: Path) -> tuple[ModMetadata, ...]:
    result: list[ModMetadata] = []
    for path in _find_metadata_files(root):
        if path.suffix == ".json":
            result.extend(_metadata_from_json(path, root))
        else:
            result.extend(_metadata_from_toml(path, root))
    return tuple(result)


def _project_name(
    root: Path,
    gradle_files: tuple[GradleFile, ...],
    metadata: tuple[ModMetadata, ...],
) -> str:
    for item in gradle_files:
        if item.kind == "settings":
            match = _SETTINGS_NAME_RE.search(item.content)
            if match:
                return match.group("value")
    properties: dict[str, str] = {}
    for item in gradle_files:
        if item.kind == "properties":
            properties.update(_parse_properties(item.content))
    for key in ("mod_name", "mod_id", "archives_base_name"):
        value = _property(properties, key)
        if value:
            return value
    if metadata:
        return metadata[0].name or metadata[0].mod_id
    return root.name


def inspect_project(path: str | Path) -> ProjectInfo:
    """Inspect a Gradle/Java project without writing to it."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise ProjectError(f"project directory does not exist: {path}")
    gradle_files = _find_gradle_files(root)
    java_paths = sorted(
        _relative(root, item) for item in _iter_files(root) if item.suffix == ".java"
    )
    if not gradle_files and not java_paths:
        raise ProjectError(
            f"no Gradle files or Java sources found in project: {root}"
        )
    loader, minecraft_version, loader_version, warnings = _detect_versions(gradle_files)
    dependencies = _parse_dependencies(gradle_files) + _version_catalog_dependencies(root)
    metadata = _read_mod_metadata(root)
    if not gradle_files:
        warnings.append("No Gradle files found; inspected Java sources only.")
    source_roots: list[str] = []
    for relative in java_paths:
        parts = Path(relative).parts
        if "src" in parts and "java" in parts:
            index = parts.index("java")
            source_roots.append(Path(*parts[: index + 1]).as_posix())
        else:
            source_roots.append(Path(relative).parent.as_posix())
    unique_roots = tuple(dict.fromkeys(source_roots))
    if not java_paths:
        warnings.append("No Java source files found.")
    if not metadata:
        warnings.append("No mod metadata file found.")
    if loader is Loader.GENERAL:
        warnings.append("Could not identify Forge, NeoForge, or Fabric from Gradle files.")
    return ProjectInfo(
        root=root,
        name=_project_name(root, gradle_files, metadata),
        loader=loader,
        minecraft_version=minecraft_version,
        loader_version=loader_version,
        gradle_files=gradle_files,
        dependencies=tuple(dependencies),
        mod_metadata=metadata,
        java_files=tuple(java_paths),
        source_roots=unique_roots,
        warnings=tuple(warnings),
    )
