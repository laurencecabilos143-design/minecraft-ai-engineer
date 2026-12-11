"""Capture real Minecraft client screenshots through the safe command runner."""

from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from mcai.config import RuntimeSettings
from mcai.errors import CommandRejected, ExecutionError, RuntimeFailure

from .models import RuntimeRun, ScreenshotRecord

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]")
_MIN_SCREENSHOT_BYTES = 16


@dataclass(frozen=True)
class ScreenshotCapability:
    available: bool
    display: str
    xdotool: str | None
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "available": self.available,
            "display": self.display,
            "xdotool": self.xdotool,
            "reason": self.reason,
        }


def detect_screenshot_capability(
    settings: RuntimeSettings,
    *,
    env: Mapping[str, str],
    which: Callable[[str], str | None],
) -> ScreenshotCapability:
    display = settings.display or env.get("DISPLAY", "").strip()
    xdotool = which("xdotool")
    if not display:
        return ScreenshotCapability(
            available=False,
            display="",
            xdotool=xdotool,
            reason="no X11 DISPLAY is configured for Minecraft screenshot capture",
        )
    if not xdotool:
        return ScreenshotCapability(
            available=False,
            display=display,
            xdotool=None,
            reason="xdotool is not installed or not on PATH",
        )
    return ScreenshotCapability(
        available=True,
        display=display,
        xdotool=xdotool,
        reason="Minecraft F2 screenshots can be triggered with xdotool",
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_name(name: str) -> str:
    return _SAFE_NAME_RE.sub("_", name)[:120] or "screenshot.png"


def _screenshot_files(directory: Path) -> set[Path]:
    try:
        root = directory.resolve()
    except OSError:
        return set()
    if not root.is_dir():
        return set()
    files: set[Path] = set()
    for path in root.glob("*.png"):
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                continue
            if resolved.is_file() and resolved.stat().st_size >= _MIN_SCREENSHOT_BYTES:
                files.add(resolved)
        except OSError:
            continue
    return files


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _wait_for_new_screenshot(
    directory: Path,
    before: set[Path],
    *,
    timeout: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> Path:
    deadline = clock() + timeout
    while clock() < deadline:
        new = sorted(
            _screenshot_files(directory) - before,
            key=_mtime,
        )
        if new:
            candidate = new[-1]
            try:
                first_size = candidate.stat().st_size
            except OSError:
                sleep(0.2)
                continue
            sleep(0.2)
            try:
                if candidate.stat().st_size == first_size:
                    return candidate
            except OSError:
                pass
        sleep(0.2)
    raise RuntimeFailure(
        "Minecraft did not write a new screenshot after the F2 key; check that "
        "the client window is focused and the world is loaded"
    )


def _validated_record(
    target: Path,
    runtime_dir: Path,
    *,
    viewpoint: str,
) -> ScreenshotRecord:
    from mcai.vision.images import load_image

    try:
        loaded = load_image(
            target,
            _default_vision_settings(),
            source="minecraft",
            display_path=target.relative_to(runtime_dir).as_posix(),
            role="runtime_screenshot",
        )
    except Exception as exc:
        raise RuntimeFailure(f"captured screenshot is not a valid PNG/JPEG: {exc}") from exc
    return ScreenshotRecord(
        path=target.relative_to(runtime_dir).as_posix(),
        viewpoint=viewpoint,
        captured_at=_now(),
        source="minecraft_f2",
        sha256=loaded.info.sha256,
        width=loaded.info.width,
        height=loaded.info.height,
        size_bytes=loaded.info.size_bytes,
    )


def _default_vision_settings():
    from mcai.config import VisionSettings

    return VisionSettings()


def capture_minecraft_screenshots(
    run: RuntimeRun,
    settings: RuntimeSettings,
    *,
    runner: object,
    env: Mapping[str, str],
    which: Callable[[str], str | None],
    count: int = 1,
    timeout: float | None = None,
    interval: float | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[ScreenshotRecord, ...]:
    """Press F2 in the focused Minecraft window and retain validated PNG files."""
    if count < 1:
        raise RuntimeFailure("screenshot count must be positive")
    if count > settings.max_screenshots:
        raise RuntimeFailure(
            f"screenshot count {count} exceeds runtime.max_screenshots "
            f"({settings.max_screenshots})"
        )
    if timeout is not None and timeout < 0:
        raise RuntimeFailure("screenshot timeout must be non-negative")
    if interval is not None and interval < 0:
        raise RuntimeFailure("screenshot interval must be non-negative")
    capability = detect_screenshot_capability(settings, env=env, which=which)
    if not capability.available:
        raise RuntimeFailure(capability.reason)

    runtime_dir = Path(run.runtime_dir).expanduser().resolve()
    snapshot = (runtime_dir / run.project_snapshot).resolve()
    if not snapshot.is_relative_to(runtime_dir):
        raise RuntimeFailure("runtime project snapshot escapes the runtime directory")
    screenshot_dir = (snapshot / "run" / "screenshots").resolve()
    output_dir = (runtime_dir / "screenshots").resolve()
    if not screenshot_dir.is_relative_to(runtime_dir):
        raise RuntimeFailure("screenshot directory escapes the runtime directory")
    if not output_dir.is_relative_to(runtime_dir):
        raise RuntimeFailure("screenshot output directory escapes the runtime directory")
    try:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeFailure(f"cannot create screenshot directories: {exc}") from exc

    before = _screenshot_files(screenshot_dir)
    records: list[ScreenshotRecord] = []
    wait_timeout = timeout if timeout is not None else settings.capture_timeout_seconds
    wait_interval = interval if interval is not None else settings.capture_interval_seconds
    overrides = {"DISPLAY": capability.display}
    command = (
        capability.xdotool,
        "search",
        "--onlyvisible",
        "--name",
        "Minecraft",
        "windowactivate",
        "--sync",
        "key",
        "F2",
    )
    for index in range(count):
        try:
            result = runner.run(
                command,
                cwd=runtime_dir,
                env=overrides,
                timeout=10.0,
            )
        except (CommandRejected, ExecutionError) as exc:
            raise RuntimeFailure(f"cannot trigger Minecraft screenshot: {exc}") from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeFailure(
                "cannot trigger Minecraft screenshot with xdotool"
                + (f": {detail}" if detail else "")
            )
        source = _wait_for_new_screenshot(
            screenshot_dir,
            before,
            timeout=wait_timeout,
            sleep=sleep,
            clock=clock,
        )
        target = output_dir / _safe_name(source.name)
        try:
            shutil.copy2(source, target)
        except OSError as exc:
            raise RuntimeFailure(f"cannot retain screenshot {source}: {exc}") from exc
        records.append(_validated_record(target, runtime_dir, viewpoint="current"))
        before.add(source)
        if index + 1 < count:
            sleep(wait_interval)
    return tuple(records)
