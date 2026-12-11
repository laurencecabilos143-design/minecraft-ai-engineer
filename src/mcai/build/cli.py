"""CLI commands for safe Gradle inspection, builds, and reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai.config import Settings
from mcai.project.detection import inspect_project

from .models import BuildEnvironment, BuildReport
from .research import research_build_report
from .service import BuildService


def _add_project_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="explicit project directory; all build work stays inside it",
    )


def register_build_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "build",
        help="inspect, build, clean, and report on a Minecraft mod project",
    )
    sub = parser.add_subparsers(dest="build_command", required=True)

    inspect = sub.add_parser("inspect", help="detect Java, Gradle, loader, and compatibility")
    _add_project_argument(inspect)
    inspect.add_argument("--json", action="store_true")

    setup = sub.add_parser("setup", help="write local build metadata; never edits project config")
    _add_project_argument(setup)
    setup.add_argument("--json", action="store_true")

    run = sub.add_parser("run", help="run an allowlisted Gradle task")
    _add_project_argument(run)
    run.add_argument(
        "--task",
        action="append",
        default=[],
        metavar="TASK",
        help="allowlisted Gradle task; repeat for multiple tasks (default: build)",
    )
    run.add_argument("--timeout", type=float, default=None, help="timeout in seconds")
    run.add_argument("--offline", action="store_true", help="pass Gradle --offline")
    run.add_argument("--stacktrace", action="store_true", help="pass Gradle --stacktrace")
    run.add_argument(
        "--approve",
        action="store_true",
        help="required for destructive tasks such as clean",
    )
    run.add_argument("--json", action="store_true")

    clean = sub.add_parser("clean", help="run the allowlisted clean task after approval")
    _add_project_argument(clean)
    clean.add_argument("--timeout", type=float, default=None, help="timeout in seconds")
    clean.add_argument("--offline", action="store_true", help="pass Gradle --offline")
    clean.add_argument("--stacktrace", action="store_true", help="pass Gradle --stacktrace")
    clean.add_argument("--approve", action="store_true", help="required to delete build outputs")
    clean.add_argument("--json", action="store_true")

    report = sub.add_parser("report", help="show the latest saved build report")
    _add_project_argument(report)
    report.add_argument("--run", default=None, help="run id or .mcai/build/runs/... path")
    report.add_argument("--research", action="store_true", help="attach cited documentation")
    report.add_argument("--db", type=Path, default=None, help="knowledge database path")
    report.add_argument("--research-limit", type=int, default=3)
    report.add_argument("--json", action="store_true")


def _print_environment(environment: BuildEnvironment) -> None:
    print(f"Project: {environment.project_name}")
    print(f"Loader: {environment.loader} {environment.loader_version}".rstrip())
    print(f"Minecraft: {environment.minecraft_version}")
    print(f"Build files: {', '.join(environment.build_files) or 'none'}")
    print(f"Source roots: {', '.join(environment.source_roots) or 'none'}")
    print(
        "Java: "
        + (environment.java.version or "unknown")
        + (f" at {environment.java.java_path}" if environment.java.java_path else "")
    )
    print(f"Required Java: {environment.required_java or 'unknown'}")
    print(f"Java compatible: {environment.java_compatible}")
    print(
        "Gradle wrapper: "
        + (environment.gradle.wrapper_path or "none")
        + (f" (version {environment.gradle.wrapper_version})" if environment.gradle.wrapper_version else "")
    )
    print(
        "Gradle command: "
        + (environment.gradle_executable or "missing")
        + f" via {environment.gradle_source}"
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


def _append_research(markdown: str, research: dict | None, warnings: tuple[str, ...]) -> str:
    text = markdown.rstrip()
    if research is not None:
        text += "\n\n## Related documentation\n\n"
        text += str(research.get("answer", "")).strip() + "\n"
        citations = research.get("citations", [])
        if citations:
            text += "\n### Citations\n\n"
            for citation in citations:
                text += f"- [{citation.get('index')}] {citation.get('title')} — {citation.get('url')}\n"
    if warnings:
        text += "\n## Research warnings\n\n"
        text += "\n".join(f"- {warning}" for warning in warnings) + "\n"
    return text + "\n"


def _print_report(report: BuildReport) -> None:
    sys.stdout.write(report.to_markdown())


def handle_build(args: argparse.Namespace, settings: Settings) -> int:
    project = inspect_project(args.project)
    service = BuildService(project, settings)
    command = args.build_command

    if command == "inspect":
        environment = service.inspect()
        if args.json:
            print(json.dumps(environment.to_dict(), indent=2, sort_keys=True))
        else:
            _print_environment(environment)
        return 0

    if command == "setup":
        environment, path = service.setup()
        if args.json:
            print(
                json.dumps(
                    {
                        "environment": environment.to_dict(),
                        "metadata_path": path.relative_to(project.root).as_posix(),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            _print_environment(environment)
            print(f"Build metadata: {path.relative_to(project.root).as_posix()}")
            print("Project configuration was not modified.")
        return 0

    if command == "run":
        report = service.run(
            args.task,
            timeout=args.timeout,
            offline=args.offline,
            stacktrace=args.stacktrace,
            approve=args.approve,
        )
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            _print_report(report)
        return 0 if report.success else 1

    if command == "clean":
        report = service.clean(
            timeout=args.timeout,
            offline=args.offline,
            stacktrace=args.stacktrace,
            approve=args.approve,
        )
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            _print_report(report)
        return 0 if report.success else 1

    if command == "report":
        report = service.load_report(args.run)
        research = None
        warnings: tuple[str, ...] = ()
        if args.research:
            db_path = args.db or settings.knowledge.database_path
            research, warnings = research_build_report(
                report,
                settings=settings,
                db_path=db_path,
                limit=args.research_limit,
            )
        if args.json:
            data = report.to_dict()
            if args.research:
                data["research"] = research
                data["research_warnings"] = list(warnings)
            print(json.dumps(data, indent=2, sort_keys=True))
        else:
            if args.research:
                sys.stdout.write(_append_research(report.to_markdown(), research, warnings))
            else:
                _print_report(report)
        return 0 if report.success else 1

    raise argparse.ArgumentError(None, f"unknown build command: {command}")
