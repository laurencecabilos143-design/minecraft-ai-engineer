"""Command-line interface for the control plane."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai import __version__
from mcai.config import find_config_path, load_settings
from mcai.errors import (
    BuildError,
    CommandRejected,
    ConfigError,
    ExecutionError,
    ImprovementError,
    KnowledgeError,
    MobileError,
    ProjectError,
    RuntimeFailure,
    VisionError,
)
from mcai.execution import SafeCommandRunner
from mcai.knowledge.cli import (
    handle_ask,
    handle_knowledge,
    handle_research,
    register_ask_subparser,
    register_knowledge_subparser,
    register_research_subparser,
)
from mcai.build.cli import handle_build, register_build_subparser
from mcai.improve.cli import handle_improve, register_improve_subparser
from mcai.logging import configure_logging
from mcai.mobile.cli import handle_mobile, register_mobile_subparser
from mcai.runtime.cli import handle_runtime, register_runtime_subparser
from mcai.vision.cli import handle_vision, register_vision_subparser
from mcai.project.cli import (
    handle_code,
    handle_project,
    register_code_subparser,
    register_project_subparser,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcai",
        description="Minecraft AI Engineer control plane",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="path to a TOML config file (default: config/mcai.toml if present)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="subcommand", required=True)
    subparsers.add_parser("version", help="print the installed version")

    config_parser = subparsers.add_parser(
        "config", help="inspect and validate configuration"
    )
    config_subparsers = config_parser.add_subparsers(
        dest="config_command", required=True
    )
    config_subparsers.add_parser(
        "show", help="print the resolved configuration as JSON"
    )
    config_subparsers.add_parser(
        "check", help="validate configuration and report its source"
    )

    run_parser = subparsers.add_parser(
        "run", help="run a command under the safe execution policy"
    )
    run_parser.add_argument(
        "--cwd",
        type=Path,
        default=None,
        help="working directory; must be inside the configured workspace root",
    )
    run_parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="override the configured timeout in seconds",
    )
    run_parser.add_argument(
        "--json",
        action="store_true",
        help="print the command result as JSON",
    )
    run_parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="command and arguments; use -- before the command",
    )

    register_knowledge_subparser(subparsers)
    register_research_subparser(subparsers)
    register_ask_subparser(subparsers)
    register_project_subparser(subparsers)
    register_code_subparser(subparsers)
    register_build_subparser(subparsers)
    register_runtime_subparser(subparsers)
    register_vision_subparser(subparsers)
    register_improve_subparser(subparsers)
    register_mobile_subparser(subparsers)
    return parser


def _handle_config(args: argparse.Namespace, settings: object) -> int:
    if args.config_command == "show":
        print(json.dumps(settings.to_dict(), indent=2, sort_keys=True))  # type: ignore[attr-defined]
        return 0
    if args.config_command == "check":
        path = find_config_path(args.config)
        source = str(path) if path is not None else "defaults"
        print(f"configuration OK: {source}")
        return 0
    raise ConfigError(f"unknown config command: {args.config_command}")


def _handle_run(args: argparse.Namespace, settings: object) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise CommandRejected(
            "no command provided; use: mcai run -- <command> [args...]"
        )

    configure_logging(settings)  # type: ignore[arg-type]
    runner = SafeCommandRunner.from_settings(settings)  # type: ignore[arg-type]
    result = runner.run(command, cwd=args.cwd, timeout=args.timeout)

    if args.json:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        if result.stdout:
            sys.stdout.write(result.stdout)
            if not result.stdout.endswith("\n"):
                sys.stdout.write("\n")
        if result.stderr:
            sys.stderr.write(result.stderr)
            if not result.stderr.endswith("\n"):
                sys.stderr.write("\n")
        status = "timed out" if result.timed_out else f"exit {result.returncode}"
        print(f"mcai: {status} in {result.duration_seconds:.3f}s", file=sys.stderr)

    if result.timed_out:
        return 124
    if result.returncode == 0:
        return 0
    if result.returncode < 0:
        return min(128 + abs(result.returncode), 255)
    return min(result.returncode, 255)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.subcommand == "version":
            print(__version__)
            return 0

        settings = load_settings(args.config)
        if args.subcommand == "config":
            return _handle_config(args, settings)
        if args.subcommand == "run":
            return _handle_run(args, settings)
        if args.subcommand == "knowledge":
            configure_logging(settings)
            return handle_knowledge(args, settings)
        if args.subcommand == "research":
            configure_logging(settings)
            return handle_research(args, settings)
        if args.subcommand == "ask":
            configure_logging(settings)
            return handle_ask(args, settings)
        if args.subcommand == "project":
            configure_logging(settings)
            return handle_project(args, settings)
        if args.subcommand == "code":
            configure_logging(settings)
            return handle_code(args, settings)
        if args.subcommand == "build":
            configure_logging(settings)
            return handle_build(args, settings)
        if args.subcommand == "runtime":
            configure_logging(settings)
            return handle_runtime(args, settings)
        if args.subcommand == "vision":
            configure_logging(settings)
            return handle_vision(args, settings)
        if args.subcommand == "improve":
            configure_logging(settings)
            return handle_improve(args, settings)
        if args.subcommand == "mobile":
            configure_logging(settings)
            return handle_mobile(args, settings)
    except (
        BuildError,
        ConfigError,
        CommandRejected,
        ExecutionError,
        ImprovementError,
        KnowledgeError,
        MobileError,
        ProjectError,
        RuntimeFailure,
        VisionError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    parser.error(f"unknown command: {args.subcommand}")
    return 2
