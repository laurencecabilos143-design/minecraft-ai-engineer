"""Detect Java, Gradle, loader, and compatibility state for a project."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Callable, Mapping

from mcai.knowledge.models import Loader
from mcai.project.models import ProjectInfo

from .models import BuildEnvironment, GradleInfo, JavaInfo

SUPPORTED_TARGETS: dict[tuple[str, str], int] = {
    ("forge", "1.20.1"): 17,
    ("neoforge", "1.21.1"): 21,
}

_GRADLE_DISTRIBUTION_RE = re.compile(
    r"gradle-(?P<version>\d+(?:\.\d+)+)-(?:bin|all)\.zip"
)
_JAVA_VERSION_RE = re.compile(r"^(?:1\.)?(?P<major>\d+)")


def required_java_for(minecraft_version: str) -> int | None:
    """Return the expected Java major version for a Minecraft version."""
    match = re.match(r"^(?P<major>\d+)\.(?P<minor>\d+)(?:\.(?P<patch>\d+))?", minecraft_version)
    if not match:
        return None
    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch") or 0)
    if major != 1:
        return None
    if (minor, patch) >= (20, 5):
        return 21
    if (minor, patch) >= (18, 0):
        return 17
    if (minor, patch) >= (17, 0):
        return 16
    return 8


def _major_from_version(version: str) -> int | None:
    match = _JAVA_VERSION_RE.match(version.strip())
    return int(match.group("major")) if match else None


def _read_release_version(home: Path) -> str:
    release = home / "release"
    try:
        text = release.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in text.splitlines():
        if line.startswith("JAVA_VERSION="):
            return line.split("=", 1)[1].strip().strip("'\"")
    return ""


def _read_wrapper_version(root: Path) -> tuple[str, str]:
    properties = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
    try:
        text = properties.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""
    match = _GRADLE_DISTRIBUTION_RE.search(text)
    if match:
        return match.group("version"), "gradle-wrapper.properties"
    return "", ""


def _which_factory(env: Mapping[str, str]) -> Callable[[str], str | None]:
    path = env.get("PATH")

    def which(name: str) -> str | None:
        found = shutil.which(name, path=path)
        return str(Path(found).resolve()) if found else None

    return which


def _loader_value(loader: Loader) -> str:
    return loader.value if isinstance(loader, Loader) else str(loader)


def _check_dependencies(project: ProjectInfo, env: Mapping[str, str]) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    warnings: list[str] = []
    coordinates = [dependency.coordinate for dependency in project.dependencies]
    combined = "\n".join(item.content for item in project.gradle_files)
    lower = combined.lower()
    loader = project.loader

    if loader is Loader.FORGE:
        has_forge = any("net.minecraftforge:forge" in item for item in coordinates)
        if not has_forge and "net.minecraftforge.gradle" not in lower:
            missing.append(
                "Forge dependency coordinate `net.minecraftforge:forge` or the ForgeGradle plugin"
            )
    elif loader is Loader.NEOFORGE:
        has_neoforge = any("net.neoforged:neoforge" in item for item in coordinates)
        if not has_neoforge and "net.neoforged.moddev" not in lower:
            missing.append(
                "NeoForge dependency coordinate `net.neoforged:neoforge` or the ModDevGradle plugin"
            )
    if "minecraft" not in lower and not any(
        item.startswith("net.minecraft") for item in coordinates
    ):
        missing.append("Minecraft dependency or Minecraft version block")

    if project.mod_metadata:
        for metadata in project.mod_metadata:
            dependency_ids = {item.mod_id.lower() for item in metadata.dependencies}
            expected = {"forge"} if loader is Loader.FORGE else (
                {"neoforge"} if loader is Loader.NEOFORGE else set()
            )
            if expected and not expected.intersection(dependency_ids):
                warnings.append(
                    f"{metadata.path} does not declare a {next(iter(expected))} dependency."
                )

    cache_root = Path(
        env.get("GRADLE_USER_HOME") or str(Path.home() / ".gradle")
    ).expanduser()
    for dependency in project.dependencies:
        if not (dependency.group and dependency.name and dependency.version):
            continue
        cached = (
            cache_root
            / "caches"
            / "modules-2"
            / "files-2.1"
            / dependency.group
            / dependency.name
            / dependency.version
        )
        if not cached.is_dir():
            warnings.append(
                f"Dependency not found in the local Gradle cache: "
                f"{dependency.coordinate}; Gradle may download it."
            )
    return missing, warnings


def detect_build_environment(
    project: ProjectInfo,
    *,
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> BuildEnvironment:
    """Inspect tools and compatibility without running Gradle."""
    env = os.environ if env is None else env
    which = which or _which_factory(env)
    root = project.root
    warnings: list[str] = []
    errors: list[str] = []

    java_home_text = env.get("JAVA_HOME", "").strip()
    java_home = Path(java_home_text).expanduser() if java_home_text else None
    release_version = _read_release_version(java_home) if java_home else ""
    if release_version:
        java_version = release_version
        java_source = "JAVA_HOME/release"
    else:
        java_version = ""
        java_source = "unknown"
    java_path = (
        str((java_home / "bin" / "java").resolve())
        if java_home and (java_home / "bin" / "java").is_file()
        else which("java")
    )
    javac_path = (
        str((java_home / "bin" / "javac").resolve())
        if java_home and (java_home / "bin" / "javac").is_file()
        else which("javac")
    )
    if java_home and not java_version:
        warnings.append(
            f"JAVA_HOME is set to {java_home}, but its release file has no JAVA_VERSION."
        )
    if not java_path:
        warnings.append("No Java executable was found in JAVA_HOME or PATH.")
    elif not java_version:
        warnings.append(
            "Java version is unknown; set JAVA_HOME to a JDK with a release file "
            "so compatibility can be checked."
        )

    wrapper_path: Path | None = None
    wrapper_names = ("gradlew.bat", "gradlew") if os.name == "nt" else ("gradlew",)
    for name in wrapper_names:
        candidate = root / name
        if candidate.is_file():
            wrapper_path = candidate
            break
    wrapper_executable = bool(wrapper_path and os.access(wrapper_path, os.X_OK))
    wrapper_version, wrapper_source = _read_wrapper_version(root)
    gradle_path = which("gradle")
    gradle_version = ""
    gradle_source = "PATH (version unknown)" if gradle_path else "missing"

    if wrapper_path and not wrapper_version:
        warnings.append(
            "Gradle wrapper is present but its version could not be read from "
            "gradle/wrapper/gradle-wrapper.properties."
        )
    if wrapper_path and not wrapper_executable:
        if gradle_path:
            warnings.append(
                "Gradle wrapper is not executable; falling back to gradle from PATH."
            )
        else:
            errors.append(
                "Gradle wrapper is not executable and no gradle executable was found."
            )
    if not wrapper_path:
        if gradle_path:
            warnings.append(
                "No project Gradle wrapper found; using gradle from PATH. "
                "A wrapper is recommended for reproducibility."
            )
        else:
            errors.append(
                "No Gradle wrapper or gradle executable was found; cannot run a build."
            )

    required_java = required_java_for(project.minecraft_version)
    java_major = _major_from_version(java_version) if java_version else None
    if required_java is None:
        warnings.append(
            f"Could not determine the required Java version for "
            f"Minecraft {project.minecraft_version}."
        )
        java_compatible: bool | None = None
    elif java_major is None:
        java_compatible = None
    elif java_major < required_java:
        java_compatible = False
        errors.append(
            f"Java {java_major} is too old for Minecraft {project.minecraft_version}; "
            f"Java {required_java} is required."
        )
    else:
        java_compatible = True
        if java_major > required_java:
            warnings.append(
                f"Java {java_major} is newer than the expected Java {required_java} for "
                f"Minecraft {project.minecraft_version}; use a Gradle toolchain if needed."
            )

    loader_name = _loader_value(project.loader)
    target = (loader_name, project.minecraft_version)
    if target not in SUPPORTED_TARGETS and loader_name in {"forge", "neoforge"}:
        warnings.append(
            f"The combination {loader_name} {project.minecraft_version} is not one of "
            "the explicitly tested targets (Forge 1.20.1, NeoForge 1.21.1)."
        )
    if wrapper_version:
        wrapper_major = _major_from_version(wrapper_version)
        if wrapper_major is not None and wrapper_major < 8:
            warnings.append(
                f"Gradle {wrapper_version} may be too old for modern Forge/NeoForge builds."
            )

    missing, dependency_warnings = _check_dependencies(project, env)
    warnings.extend(dependency_warnings)

    return BuildEnvironment(
        project_name=project.name,
        loader=loader_name,
        minecraft_version=project.minecraft_version,
        loader_version=project.loader_version,
        build_files=tuple(item.path for item in project.gradle_files),
        source_roots=project.source_roots,
        java=JavaInfo(
            home=str(java_home) if java_home else None,
            java_path=java_path,
            javac_path=javac_path,
            version=java_version,
            major=java_major,
            version_source=java_source,
        ),
        gradle=GradleInfo(
            wrapper_path=str(wrapper_path) if wrapper_path else None,
            wrapper_executable=wrapper_executable,
            wrapper_version=wrapper_version,
            wrapper_version_source=wrapper_source,
            gradle_path=gradle_path,
            gradle_version=gradle_version,
            gradle_version_source=gradle_source,
        ),
        required_java=required_java,
        java_compatible=java_compatible,
        missing_dependencies=tuple(dict.fromkeys(missing)),
        warnings=tuple(dict.fromkeys(warnings)),
        errors=tuple(dict.fromkeys(errors)),
    )
