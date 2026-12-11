"""Detect Java installations, launch configurations, and container runtime state."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Callable, Mapping

from mcai.build.environment import detect_build_environment, required_java_for
from mcai.config.models import RuntimeSettings
from mcai.knowledge.models import Loader
from mcai.project.models import ProjectInfo

from .models import (
    ContainerEngine,
    JavaInstallation,
    LaunchConfig,
    RuntimeEnvironment,
)

SUPPORTED_RUNTIME_TARGETS: frozenset[tuple[str, str]] = frozenset(
    {("forge", "1.20.1"), ("neoforge", "1.21.1")}
)
_JAVA_VERSION_RE = re.compile(r"^(?:1\.)?(?P<major>\d+)")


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


def _which_factory(env: Mapping[str, str]) -> Callable[[str], str | None]:
    path = env.get("PATH")

    def which(name: str) -> str | None:
        found = shutil.which(name, path=path)
        return str(Path(found).resolve()) if found else None

    return which


def _java_home_candidates(
    env: Mapping[str, str], which: Callable[[str], str | None]
) -> list[tuple[Path, str]]:
    candidates: list[tuple[Path, str]] = []
    home_text = env.get("JAVA_HOME", "").strip()
    if home_text:
        candidates.append((Path(home_text).expanduser(), "JAVA_HOME"))

    java_path = which("java")
    if java_path:
        candidates.append((Path(java_path).resolve().parent.parent, "PATH"))

    common = [
        Path("/usr/lib/jvm"),
        Path.home() / ".sdkman" / "candidates" / "java",
        Path("/Library/Java/JavaVirtualMachines"),
    ]
    for root in common:
        try:
            children = sorted(root.iterdir(), key=lambda item: item.name)
        except OSError:
            continue
        for child in children:
            if child.is_dir():
                candidates.append((child, "common location"))
                mac_home = child / "Contents" / "Home"
                if mac_home.is_dir():
                    candidates.append((mac_home, "common location"))
    return candidates


def detect_java_installations(
    *,
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> tuple[JavaInstallation, ...]:
    """Find Java installations without executing Java."""
    env = os.environ if env is None else env
    which = which or _which_factory(env)
    found: dict[str, JavaInstallation] = {}

    for home, source in _java_home_candidates(env, which):
        home = home.expanduser()
        java_path = home / "bin" / "java"
        javac_path = home / "bin" / "javac"
        if not java_path.is_file():
            continue
        version = _read_release_version(home)
        key = str(home.resolve())
        found[key] = JavaInstallation(
            home=str(home.resolve()),
            java_path=str(java_path.resolve()),
            javac_path=str(javac_path.resolve()) if javac_path.is_file() else None,
            version=version,
            major=_major_from_version(version) if version else None,
            source=source,
            is_jdk=javac_path.is_file(),
        )

    for name in ("java", "javac"):
        path_text = which(name)
        if not path_text:
            continue
        path = Path(path_text).resolve()
        home = path.parent.parent
        key = str(home)
        if key in found:
            continue
        version = _read_release_version(home)
        java_path = home / "bin" / "java"
        javac_path = home / "bin" / "javac"
        found[key] = JavaInstallation(
            home=str(home),
            java_path=str(java_path.resolve()) if java_path.is_file() else str(path),
            javac_path=str(javac_path.resolve()) if javac_path.is_file() else None,
            version=version,
            major=_major_from_version(version) if version else None,
            source="PATH",
            is_jdk=javac_path.is_file(),
        )

    return tuple(
        sorted(
            found.values(),
            key=lambda item: (
                item.major is None,
                -(item.major or 0),
                item.home or "",
            ),
        )
    )


def select_java(
    installations: tuple[JavaInstallation, ...], required: int | None
) -> JavaInstallation | None:
    if not installations:
        return None
    if required is not None:
        for item in installations:
            if item.major == required:
                return item
    for item in installations:
        if item.major is not None:
            return item
    return installations[0]


def detect_container_engine(
    configured: str,
    *,
    which: Callable[[str], str | None] | None = None,
    env: Mapping[str, str] | None = None,
) -> ContainerEngine:
    env = os.environ if env is None else env
    which = which or _which_factory(env)
    requested = configured.strip().lower()
    names = ("docker", "podman") if requested == "auto" else (requested,)
    for name in names:
        if name not in {"docker", "podman"}:
            continue
        found = which(name)
        if found:
            return ContainerEngine(
                name=name,
                path=found,
                available=True,
                reason=f"{name} was found; daemon availability is checked at launch",
            )
    if requested == "auto":
        reason = "No docker or podman executable was found on PATH."
    else:
        reason = f"Configured container engine is not executable: {requested}"
    return ContainerEngine(name=requested or "none", path=None, available=False, reason=reason)


def _supported_target(project: ProjectInfo) -> bool:
    loader = project.loader.value if isinstance(project.loader, Loader) else str(project.loader)
    return (loader, project.minecraft_version) in SUPPORTED_RUNTIME_TARGETS


def detect_launch_configs(
    project: ProjectInfo,
    build_environment: object,
    *,
    supported_target: bool,
    backend: str = "container",
    host_execution_allowed: bool = False,
    display: str = "",
) -> tuple[LaunchConfig, ...]:
    wrapper = getattr(getattr(build_environment, "gradle", None), "wrapper_path", None)
    executable = bool(
        getattr(getattr(build_environment, "gradle", None), "wrapper_executable", False)
    )
    java_compatible = getattr(build_environment, "java_compatible", None)
    base_ok = supported_target and bool(wrapper) and executable and java_compatible is not False
    if not supported_target:
        reason = "Only Forge 1.20.1 and NeoForge 1.21.1 are explicitly supported."
    elif not wrapper:
        reason = "No project Gradle wrapper was found."
    elif not executable:
        reason = "The project Gradle wrapper is not executable."
    elif java_compatible is False:
        reason = "The selected Java version is too old for this target."
    elif backend == "host" and not host_execution_allowed:
        reason = "Host execution is disabled by runtime.allow_host_execution."
    else:
        reason = (
            "Prepared for host launch; requires an explicit --approve."
            if backend == "host"
            else "Prepared for container-only launch."
        )

    server_ok = base_ok and (backend == "container" or host_execution_allowed)
    client_ok = server_ok and (backend == "container" or bool(display))
    client_reason = reason
    if backend == "host" and server_ok and not display:
        client_reason = "Host client capture requires runtime.display."

    return (
        LaunchConfig(
            side="server",
            task="runServer",
            available=server_ok,
            reason=reason,
            requires_display=False,
            world_support="server.properties and first-run world generation",
        ),
        LaunchConfig(
            side="client",
            task="runClient",
            available=client_ok,
            reason=client_reason,
            requires_display=True,
            world_support=(
                "manual client world loading; screenshot capture uses the current viewpoint"
                if backend == "host"
                else "manual client world loading; not automated"
            ),
        ),
    )


def detect_runtime_environment(
    project: ProjectInfo,
    runtime: RuntimeSettings,
    *,
    backend: str | None = None,
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> RuntimeEnvironment:
    """Inspect host and project capabilities without launching Minecraft."""
    env = os.environ if env is None else env
    which = which or _which_factory(env)
    selected_backend = str(backend or runtime.backend).strip().lower()
    if selected_backend not in {"container", "host"}:
        raise ValueError(f"unsupported runtime backend: {selected_backend}")
    build_environment = detect_build_environment(project, env=env, which=which)
    installations = detect_java_installations(env=env, which=which)
    required = required_java_for(project.minecraft_version)
    selected = select_java(installations, required)
    engine = detect_container_engine(runtime.container_engine, env=env, which=which)
    supported = _supported_target(project)
    launch_configs = detect_launch_configs(
        project,
        build_environment,
        supported_target=supported,
        backend=selected_backend,
        host_execution_allowed=runtime.allow_host_execution,
        display=runtime.display,
    )

    loader = project.loader.value if isinstance(project.loader, Loader) else str(project.loader)
    wrapper_path = build_environment.gradle.wrapper_path
    wrapper_executable = build_environment.gradle.wrapper_executable
    missing: list[str] = list(build_environment.missing_dependencies)
    warnings: list[str] = list(build_environment.warnings)
    errors: list[str] = list(build_environment.errors)

    if not wrapper_path:
        missing.append("Executable project Gradle wrapper (`gradlew`)")
    elif not wrapper_executable:
        missing.append("Executable project Gradle wrapper (`gradlew`)")

    if selected_backend == "host":
        if not runtime.allow_host_execution:
            errors.append(
                "Host execution is disabled; set runtime.allow_host_execution = true "
                "and use an explicit --approve."
            )
        if not installations:
            missing.append("Host Java runtime/JDK")
            errors.append("Host execution requires a Java runtime/JDK on PATH.")
        elif selected is not None and not selected.is_jdk:
            missing.append("Host JDK (`javac` not found)")
            errors.append("Host execution requires a JDK with javac.")
        if not runtime.display:
            warnings.append(
                "runtime.display is empty; host client launches and screenshot capture "
                "will be unavailable until an X11 display is configured."
            )
        warnings.append(
            "Host execution is not a container sandbox. It is intended only for a "
            "trusted, locally reviewed mod project and requires explicit approval."
        )
    else:
        if not installations:
            warnings.append(
                "No host Java runtime was found; the runtime container image must "
                "provide the required JDK."
            )
            missing.append("Java runtime/JDK on the host or in the runtime image")
        if not engine.available:
            missing.append("Container engine (docker or podman)")
            errors.append(engine.reason)
        if not runtime.image_client:
            missing.append("Client runtime container image (`runtime.image_client`)")
        if not runtime.image_server:
            missing.append("Server runtime container image (`runtime.image_server`)")
        if engine.available:
            warnings.append(
                "Container engine presence does not prove its daemon is running; "
                "`mcai runtime launch` verifies the engine response."
            )

    if not supported:
        errors.append(
            f"Unsupported runtime target {loader} {project.minecraft_version}; "
            "supported targets are Forge 1.20.1 and NeoForge 1.21.1."
        )

    return RuntimeEnvironment(
        project_name=project.name,
        project_root=str(project.root),
        loader=loader,
        minecraft_version=project.minecraft_version,
        loader_version=project.loader_version,
        java_installations=installations,
        selected_java=selected,
        required_java=required,
        java_compatible=build_environment.java_compatible,
        gradle_wrapper=wrapper_path,
        gradle_wrapper_executable=wrapper_executable,
        container_engine=engine,
        image_client=runtime.image_client,
        image_server=runtime.image_server,
        runtime_root=str(runtime.runtime_root),
        launch_configs=launch_configs,
        supported_target=supported,
        missing_dependencies=tuple(dict.fromkeys(missing)),
        warnings=tuple(dict.fromkeys(warnings)),
        errors=tuple(dict.fromkeys(errors)),
        backend=selected_backend,
        host_execution_allowed=runtime.allow_host_execution,
        display=runtime.display,
    )


def image_for_side(environment: RuntimeEnvironment, side: str) -> str:
    return environment.image_client if side == "client" else environment.image_server
