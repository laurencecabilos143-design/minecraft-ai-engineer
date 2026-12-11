"""Host runtime and real-screenshot plumbing tests using controlled fake tools."""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import pytest

from mcai.errors import RuntimeFailure
from mcai.runtime.host import host_process_running, start_host_process
from runtime_helpers import copy_project, make_service, make_settings, write_jdk
from vision_helpers import FakeVisionProvider, png_bytes


def _write_sleeping_wrapper(project: Path, seconds: float = 30.0) -> None:
    wrapper = project / "gradlew"
    wrapper.write_text(
        f"#!{sys.executable}\nimport time\ntime.sleep({seconds})\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)


def _write_fake_xdotool(tmp_path: Path, image: bytes) -> Path:
    script = tmp_path / "bin" / "xdotool"
    script.parent.mkdir(parents=True, exist_ok=True)
    encoded = base64.b64encode(image).decode("ascii")
    body = f"""#!{sys.executable}
import base64
import pathlib
import time

target = pathlib.Path("project/run/screenshots")
target.mkdir(parents=True, exist_ok=True)
name = f"2026-12-11_{{time.time_ns()}}.png"
(target / name).write_bytes(base64.b64decode("{encoded}"))
"""
    script.write_text(body, encoding="utf-8")
    script.chmod(0o755)
    return script


def _host_settings(tmp_path: Path):
    return make_settings(
        tmp_path,
        allowed_executables=("gradlew", "xdotool"),
        runtime_overrides={
            "backend": "host",
            "allow_host_execution": True,
            "display": ":99",
            "capture_screenshots": True,
            "capture_start_delay_seconds": 0.1,
            "capture_timeout_seconds": 3.0,
            "capture_interval_seconds": 0.1,
            "max_screenshots": 3,
        },
    )


def test_host_launch_capture_and_vision_handoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    project = copy_project(tmp_path)
    _write_sleeping_wrapper(project)
    jdk = write_jdk(tmp_path)
    xdotool = _write_fake_xdotool(tmp_path, png_bytes())
    monkeypatch.setenv("JAVA_HOME", str(jdk))
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))

    provider = FakeVisionProvider()
    service = make_service(
        project,
        tmp_path,
        settings=_host_settings(tmp_path),
        java_home=jdk,
        xdotool=xdotool,
        vision_provider=provider,
    )
    run = service.prepare(backend="host", side="client")
    assert run.backend == "host"
    assert run.errors == ()
    assert run.command[-1] == "runClient"

    launched = service.launch(approve=True)
    assert launched.state == "process_started"
    assert launched.pid is not None
    assert host_process_running(launched.pid, launched)

    try:
        captured = service.capture()
        assert captured.capture_status == "captured"
        assert len(captured.screenshots) == 1
        record = captured.screenshots[0]
        assert record.width == 64
        assert record.height == 48
        assert record.source == "minecraft_f2"
        assert (Path(captured.runtime_dir) / record.path).is_file()

        second = service.capture()
        assert len(second.screenshots) == 2
        assert len({item.path for item in second.screenshots}) == 2

        report = service.analyze_screenshots()
        assert report.report_path
        assert provider.calls
        updated = service.load_run(captured.run_id)
        assert updated.vision_report_path.endswith("vision-report.json")
    finally:
        service.stop()


def test_host_prepare_requires_explicit_permission(tmp_path: Path):
    project = copy_project(tmp_path)
    settings = make_settings(tmp_path, runtime_overrides={"backend": "host"})
    service = make_service(project, tmp_path, settings=settings)
    with pytest.raises(RuntimeFailure, match="host execution is disabled"):
        service.prepare(backend="host", side="client")


def test_host_process_rechecks_permission(tmp_path: Path):
    project = copy_project(tmp_path)
    _write_sleeping_wrapper(project)
    allowed = _host_settings(tmp_path)
    service = make_service(project, tmp_path, settings=allowed)
    run = service.prepare(backend="host", side="client")

    restricted = make_settings(
        tmp_path,
        runtime_overrides={"backend": "host", "allow_host_execution": False, "display": ":99"},
    )
    with pytest.raises(RuntimeFailure, match="host execution is disabled"):
        start_host_process(run, restricted.runtime, restricted.execution)


def test_host_prepare_copies_supplied_mod_jar(tmp_path: Path):
    project = copy_project(tmp_path)
    jar = tmp_path / "example.jar"
    jar.write_bytes(b"PK\x03\x04example")
    settings = make_settings(
        tmp_path,
        runtime_overrides={"backend": "host", "allow_host_execution": True, "display": ":99"},
    )
    service = make_service(project, tmp_path, settings=settings)
    run = service.prepare(backend="host", side="client", mod_jars=(jar,))
    assert run.mod_jars == ("run/mods/mod-01-example.jar",)
    assert (Path(run.runtime_dir) / run.project_snapshot / run.mod_jars[0]).read_bytes() == jar.read_bytes()


def test_screenshot_capture_requires_client_process(tmp_path: Path):
    project = copy_project(tmp_path)
    settings = make_settings(
        tmp_path,
        runtime_overrides={"backend": "host", "allow_host_execution": True, "display": ":99"},
    )
    service = make_service(project, tmp_path, settings=settings)
    run = service.prepare(backend="host", side="client")
    with pytest.raises(RuntimeFailure, match="not running"):
        service.capture(run.run_id)
