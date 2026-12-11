"""CLI commands for project inspection, Java indexing, and safe code edits."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai.config import Settings
from mcai.errors import ProjectError

from .detection import inspect_project
from .editing import ProjectEditor
from .explain import build_explanation, research_explanation
from .index import build_index, search_index
from .models import Explanation, ProjectIndex, ProjectInfo


def _add_project_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="explicit project directory; all file operations stay inside it",
    )


def register_project_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "project",
        help="inspect and index a Java/Gradle Minecraft project",
    )
    sub = parser.add_subparsers(dest="project_command", required=True)

    inspect = sub.add_parser("inspect", help="show loader, versions, metadata, and structure")
    _add_project_argument(inspect)
    inspect.add_argument("--json", action="store_true")

    index = sub.add_parser("index", help="parse Java files and report the symbol index")
    _add_project_argument(index)
    index.add_argument("--json", action="store_true")


def register_code_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "code",
        help="explain, search, diff, apply, and roll back project source",
    )
    sub = parser.add_subparsers(dest="code_command", required=True)

    explain = sub.add_parser("explain", help="explain a file, type, method, or field")
    _add_project_argument(explain)
    target = explain.add_mutually_exclusive_group(required=True)
    target.add_argument("--file", help="project-relative Java file")
    target.add_argument("--type", dest="type_name", help="type name")
    target.add_argument("--symbol", help="method, field, or type name")
    explain.add_argument(
        "--research",
        action="store_true",
        help="attach cited knowledge-base research for the project version/loader",
    )
    explain.add_argument("--db", type=Path, default=None, help="knowledge database path")
    explain.add_argument("--research-limit", type=int, default=6)
    explain.add_argument("--json", action="store_true")

    search = sub.add_parser("search", help="search indexed Java symbols")
    _add_project_argument(search)
    search.add_argument("query", nargs="+")
    search.add_argument(
        "--kind",
        choices=["all", "type", "method", "field", "package", "import", "file"],
        default="all",
    )
    search.add_argument("--category", default=None)
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--json", action="store_true")

    diff = sub.add_parser("diff", help="show a unified diff without writing")
    _add_project_argument(diff)
    _add_change_arguments(diff)

    apply = sub.add_parser("apply", help="apply a focused change after showing its diff")
    _add_project_argument(apply)
    _add_change_arguments(apply)
    apply.add_argument(
        "--approve",
        action="store_true",
        help="required to write; without it the diff is shown and the write is refused",
    )

    rollback = sub.add_parser("rollback", help="restore a previous .mcai backup")
    _add_project_argument(rollback)
    rollback.add_argument("--backup", required=True, help=".mcai/backups/... path")
    rollback.add_argument(
        "--approve",
        action="store_true",
        help="required to restore source",
    )
    rollback.add_argument("--json", action="store_true")


def _add_change_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--file", required=True, help="project-relative Java file")
    content = parser.add_mutually_exclusive_group(required=True)
    content.add_argument("--content", help="complete replacement text")
    content.add_argument(
        "--content-file",
        type=Path,
        help="project-relative file containing the complete replacement text",
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="allow creating a new file (still requires --approve on apply)",
    )
    parser.add_argument("--json", action="store_true")


def _print_project(project: ProjectInfo) -> None:
    print(f"Project: {project.name}")
    print(f"Root: {project.root}")
    print(f"Loader: {project.loader.value}")
    print(f"Minecraft: {project.minecraft_version}")
    print(f"Loader version: {project.loader_version or 'unknown'}")
    print(f"Gradle files: {len(project.gradle_files)}")
    print(f"Dependencies: {len(project.dependencies)}")
    print(f"Java files: {len(project.java_files)}")
    print(f"Source roots: {', '.join(project.source_roots) or 'none'}")
    for metadata in project.mod_metadata:
        print(
            f"Mod: {metadata.mod_id}"
            + (f" ({metadata.name})" if metadata.name else "")
            + (f" {metadata.version}" if metadata.version else "")
        )
    if project.warnings:
        print("Warnings:")
        for warning in project.warnings:
            print(f"- {warning}")


def _print_index(index: ProjectIndex) -> None:
    print(
        f"Indexed {len(index.files)} Java files, {len(index.types)} types, "
        f"{len(index.relations)} relationships."
    )
    for file in index.files:
        print(f"- {file.path}: {len(file.types)} type(s)")
    if index.warnings:
        print("Warnings:")
        for warning in index.warnings:
            print(f"- {warning}")


def _print_hits(hits) -> None:
    if not hits:
        print("No matches.")
        return
    for hit in hits:
        categories = f" [{', '.join(hit.categories)}]" if hit.categories else ""
        print(f"{hit.kind:7} {hit.name}  {hit.file}:{hit.line}{categories}")
        if hit.detail:
            print(f"        {hit.detail}")


def _content(editor: ProjectEditor, args: argparse.Namespace) -> str:
    if args.content is not None:
        return args.content
    assert args.content_file is not None
    return editor.read(args.content_file)


def _append_warnings(explanation: Explanation, warnings: tuple[str, ...]) -> Explanation:
    if not warnings:
        return explanation
    markdown = explanation.markdown.rstrip() + "\n\n## Warnings\n\n"
    markdown += "\n".join(f"- {warning}" for warning in warnings) + "\n"
    return Explanation(
        title=explanation.title,
        kind=explanation.kind,
        file=explanation.file,
        line=explanation.line,
        markdown=markdown,
        data=explanation.data,
        research=explanation.research,
        symbol_checks=explanation.symbol_checks,
        warnings=(*explanation.warnings, *warnings),
    )


def handle_project(args: argparse.Namespace, settings: Settings) -> int:
    project = inspect_project(args.project)
    if args.project_command == "inspect":
        if args.json:
            print(json.dumps(project.to_dict(), indent=2, sort_keys=True))
        else:
            _print_project(project)
        return 0
    if args.project_command == "index":
        index = build_index(project)
        if args.json:
            print(json.dumps(index.to_dict(), indent=2, sort_keys=True))
        else:
            _print_index(index)
        return 0
    raise ProjectError(f"unknown project command: {args.project_command}")


def handle_code(args: argparse.Namespace, settings: Settings) -> int:
    project = inspect_project(args.project)
    if args.code_command == "explain":
        index = build_index(project)
        explanation = build_explanation(
            index,
            file=args.file,
            type_name=args.type_name,
            symbol=args.symbol,
        )
        warnings: tuple[str, ...] = ()
        if args.research:
            db_path = args.db or settings.knowledge.database_path
            explanation, warnings = research_explanation(
                index,
                explanation,
                settings=settings,
                db_path=db_path,
                limit=args.research_limit,
            )
            explanation = _append_warnings(explanation, warnings)
        if args.json:
            print(json.dumps(explanation.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(explanation.markdown)
        return 0

    if args.code_command == "search":
        index = build_index(project)
        hits = search_index(
            index,
            " ".join(args.query),
            kind=args.kind,
            category=args.category,
            limit=args.limit,
        )
        if args.json:
            print(json.dumps([hit.to_dict() for hit in hits], indent=2, sort_keys=True))
        else:
            _print_hits(hits)
        return 0

    editor = ProjectEditor(project.root)
    if args.code_command == "diff":
        result = editor.preview(
            args.file,
            _content(editor, args),
            create=args.create,
        )
        if args.json:
            print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
        elif result.changed:
            sys.stdout.write(result.diff)
            if not result.diff.endswith("\n"):
                sys.stdout.write("\n")
        else:
            print("No changes.")
        return 0

    if args.code_command == "apply":
        new_content = _content(editor, args)
        preview = editor.preview(args.file, new_content, create=args.create)
        if preview.changed and not args.json:
            sys.stdout.write(preview.diff)
            if not preview.diff.endswith("\n"):
                sys.stdout.write("\n")
        elif not preview.changed:
            print("No changes.")
            return 0
        if not args.approve:
            if args.json:
                print(json.dumps(preview.to_dict(), indent=2, sort_keys=True))
            print(
                "refusing to write source without --approve; no files were changed",
                file=sys.stderr,
            )
            return 2
        result = editor.apply(
            args.file,
            new_content,
            create=args.create,
            approve=True,
        )
        if args.json:
            print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
        else:
            print(f"Applied change to {result.path}")
            if result.backup:
                print(f"Backup: {result.backup}")
        return 0

    if args.code_command == "rollback":
        if not args.approve:
            info = editor.backup_info(args.backup)
            if args.json:
                print(json.dumps(info, indent=2, sort_keys=True))
            else:
                print(
                    f"Backup: {info.get('backup')} -> {info.get('relative_path')} "
                    f"(existed={info.get('existed')})"
                )
            print(
                "refusing to restore source without --approve; no files were changed",
                file=sys.stderr,
            )
            return 2
        result = editor.rollback(args.backup, approve=True)
        if args.json:
            print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
        else:
            print(f"Restored {result.path} from {result.backup}")
        return 0

    raise ProjectError(f"unknown code command: {args.code_command}")
