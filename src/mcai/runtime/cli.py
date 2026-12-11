"""CLI commands for isolated Minecraft runtime preparation and evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai.config import Settings
from mcai.project.detection import inspect_project

from .models import RuntimeEnvironment, RuntimeRun, RuntimeStatus
from .service import RuntimeService


def _add_project_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="explicit mod project; runtime files are stored outside it",
    )


def _add_run_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--run", default=None, help="runtime run id (default: latest)")


def register_runtime_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "runtime",
        help="inspect, prepare, launch, stop, and report isolated Minecraft runs",
    )
    sub = parser.add_subparsers(dest="runtime_command", required=True)

    inspect = sub.add_parser("inspect", help="detect Java, launch configs, engine, and images")
    _add_project_argument(inspect)
    inspect.add_argument("--json", action="store_true")

    prepare = sub.add_parser("prepare", help="snapshot the project into a separate runtime dir")
    _add_project_argument(prepare)
    prepare.add_argument("--side", choices=("client", "server"), default="server")
    prepare.add_argument("--world", default="mcai-test", help="test world name")
    prepare.add_argument("--seed", default="0", help="test world seed")
    prepare.add_argument(
        "--accept-eula",
        action="store_true",
        help="write eula=true in the runtime copy for a server launch",
    )
    prepare.add_argument("--json", action="store_true")

    launch = sub.add_parser("launch", help="start a prepared run in an isolated container")
    _add_project_argument(launch)
    _add_run_argument(launch)
    launch.add_argument(
        "--approve",
        action="store_true",
        help="required; starts a long-running Minecraft process",
    )
    launch.add_argument("--timeout", type=float, default=None)
    launch.add_argument("--json", action="store_true")

    status = sub.add_parser("status", help="query the container state")
    _add_project_argument(status)
    _add_run_argument(status)
    status.add_argument("--json", action="store_true")

    stop = sub.add_parser("stop", help="gracefully stop the runtime container")
    _add_project_argument(stop)
    _add_run_argument(stop)
    stop.add_argument("--timeout", type=float, default=None)
    stop.add_argument("--json", action="store_true")

    report = sub.add_parser("report", help="collect logs, crashes, mods, world state, and screenshots")
    _add_project_argument(report)
    _add_run_argument(report)
    report.add_argument("--json", action="store_true")


def _print_environment(environment: RuntimeEnvironment) -> None:
    print(f"Project: {environment.project_name}")
    print(f"Loader: {environment.loader} {environment.loader_version}".rstrip())
    print(f"Minecraft: {environment.minecraft_version}")
    print(f"Supported target: {environment.supported_target}")
    print(f"Required Java: {environment.required_java or 'unknown'}")
    print(f"Java compatible: {environment.java_compatible}")
    print(f"Java installations: {len(environment.java_installations)}")
    for item in environment.java_installations:
        print(
            f"- {item.version or 'unknown'}"
            f" ({item.major if item.major is not None else '?'})"
            f" {item.home or item.java_path or 'unknown'}"
        )
    print(f"Gradle wrapper: {environment.gradle_wrapper or 'none'}")
    print(
        f"Container engine: {environment.container_engine.name} "
        f"({environment.container_engine.path or 'missing'})"
    )
    print(f"Client image: {environment.image_client or 'not configured'}")
    print(f"Server image: {environment.image_server or 'not configured'}")
    print(f"Runtime root: {environment.runtime_root}")
    print("Launch configs:")
    for item in environment.launch_configs:
        print(
            f"- {item.side}: {item.task} available={item.available} "
            f"display={item.requires_display} world={item.world_support} "
            f"({item.reason})"
        )
    if environment.missing_dependencies:
        print("Missing dependencies:")
        for item in environment.missing_dependencies:
            print(f"- {item}")
    if environment.errors:
        print("Errors:")
        for item in environment.errors:
            print(f"- {item}")
    if environment.warnings:
        print("Warnings:")
        for item in environment.warnings:
            print(f"- {item}")


def _print_run(run: RuntimeRun) -> None:
    print(f"Run: {run.run_id}")
    print(f"State: {run.state}")
    print(f"Side: {run.side}")
    print(f"World: {run.world_name} (seed {run.seed})")
    print(f"Runtime directory: {run.runtime_dir}")
    print(f"Container name: {run.container_name}")
    print(f"Container id: {run.container_id or 'none'}")
    if run.container_id:
        print("Container started; Minecraft startup is not claimed until log evidence is collected.")


def _print_status(status: RuntimeStatus) -> None:
    print(f"Run: {status.run_id}")
    print(f"State: {status.state}")
    print(f"Engine: {status.engine}")
    print(f"Container id: {status.container_id or 'none'}")
    print(f"Container started: {status.container_started}")
    print(f"Container running: {status.container_running}")
    if status.exit_code is not None:
        print(f"Exit code: {status.exit_code}")
    if status.oom_killed:
        print("OOM killed: true")
    if status.message:
        print(f"Message: {status.message}")


def handle_runtime(args: argparse.Namespace, settings: Settings) -> int:
    project = inspect_project(args.project)
    service = RuntimeService(project, settings)
    command = args.runtime_command

    if command == "inspect":
        environment = service.inspect()
        if args.json:
            print(json.dumps(environment.to_dict(), indent=2, sort_keys=True))
        else:
            _print_environment(environment)
        return 0

    if command == "prepare":
        run = service.prepare(
            side=args.side,
            world_name=args.world,
            seed=args.seed,
            accept_eula=args.accept_eula,
        )
        if args.json:
            print(json.dumps(run.to_dict(), indent=2, sort_keys=True))
        else:
            _print_run(run)
            if run.errors:
                print("Preparation recorded blocking errors; fix them before launch.")
        return 0

    if command == "launch":
        run = service.launch(
            args.run,
            approve=args.approve,
            timeout=args.timeout,
        )
        if args.json:
            print(json.dumps(run.to_dict(), indent=2, sort_keys=True))
        else:
            _print_run(run)
        return 0

    if command == "status":
        status = service.status(args.run)
        if args.json:
            print(json.dumps(status.to_dict(), indent=2, sort_keys=True))
        else:
            _print_status(status)
        return 0

    if command == "stop":
        status = service.stop(args.run, timeout=args.timeout)
        if args.json:
            print(json.dumps(status.to_dict(), indent=2, sort_keys=True))
        else:
            _print_status(status)
        return 0

    if command == "report":
        report = service.report(args.run)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(report.to_markdown())
        return 0

    raise argparse.ArgumentError(None, f"unknown runtime command: {command}")
