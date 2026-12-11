"""CLI commands for screenshot inspection, scene analysis, and comparison."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai.config import Settings
from mcai.errors import VisionError

from .images import LoadedImage
from .runtime import (
    load_runtime_images,
    runtime_screenshots_for_project,
    runtime_screenshots_from_dir,
)
from .service import VisionService


def _add_image_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--image",
        action="append",
        default=[],
        metavar="PATH",
        help="PNG/JPEG screenshot or reference image; repeat for multiple images",
    )
    parser.add_argument(
        "--runtime-dir",
        type=Path,
        default=None,
        help="Phase 4 runtime run directory containing run.json and screenshots",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=None,
        help="project whose latest Phase 4 runtime run should supply screenshots",
    )
    parser.add_argument(
        "--run",
        default=None,
        help="runtime run id (default: latest) when using --project",
    )


def register_vision_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "vision",
        help="inspect screenshots, analyze terrain, and compare reference images",
    )
    sub = parser.add_subparsers(dest="vision_command", required=True)

    inspect = sub.add_parser("inspect", help="validate images and show provider readiness")
    _add_image_source_arguments(inspect)
    inspect.add_argument("--json", action="store_true")

    analyze = sub.add_parser("analyze", help="analyze screenshots with a vision provider")
    _add_image_source_arguments(analyze)
    analyze.add_argument("--prompt", default=None, help="additional operator instruction")
    analyze.add_argument("--output", type=Path, default=None, help="report JSON path or directory")
    analyze.add_argument("--json", action="store_true")

    compare = sub.add_parser("compare", help="compare a reference image with a generated image")
    compare.add_argument("--reference", type=Path, required=True)
    compare.add_argument("--generated", type=Path, required=True)
    compare.add_argument("--prompt", default=None, help="additional operator instruction")
    compare.add_argument("--output", type=Path, default=None, help="report JSON path or directory")
    compare.add_argument("--json", action="store_true")

    report = sub.add_parser("report", help="show the latest saved visual report")
    report.add_argument("--path", type=Path, default=None, help="report JSON file or directory")
    report.add_argument("--json", action="store_true")


def _collect_images(
    args: argparse.Namespace,
    settings: Settings,
    service: VisionService,
) -> tuple[LoadedImage, ...]:
    loaded: list[LoadedImage] = []
    if args.image:
        loaded.extend(service.load_images(args.image, source="file"))
    if args.runtime_dir is not None and args.project is not None:
        raise VisionError("use either --runtime-dir or --project, not both")
    if args.runtime_dir is not None:
        screenshots = runtime_screenshots_from_dir(args.runtime_dir)
        loaded.extend(load_runtime_images(screenshots, settings))
    elif args.project is not None:
        screenshots = runtime_screenshots_for_project(
            args.project, settings, run_id=args.run
        )
        loaded.extend(load_runtime_images(screenshots, settings))
    if not loaded:
        raise VisionError(
            "no images were provided; use --image, --runtime-dir, or --project"
        )
    if len(loaded) > settings.vision.max_images:
        raise VisionError(
            f"{len(loaded)} images provided; vision.max_images is "
            f"{settings.vision.max_images}"
        )
    return tuple(loaded)


def _print_image_info(image: LoadedImage) -> None:
    info = image.info
    print(
        f"- {info.path}: {info.format} {info.width}x{info.height}, "
        f"{info.size_bytes} bytes, sha256 {info.sha256[:16]}…, "
        f"source={info.source}"
        + (f", runtime_run={info.runtime_run_id}" if info.runtime_run_id else "")
    )


def _print_inspection(service: VisionService, images: tuple[LoadedImage, ...]) -> None:
    status = service.provider_status()
    print(f"Provider: {status.provider} ({status.model})")
    print(f"Configured: {status.configured}")
    print(f"Credential present: {status.credential_present} ({status.credential_env})")
    print(f"Ready: {status.ready}")
    print(f"Reason: {status.reason}")
    print(f"Images: {len(images)}")
    for image in images:
        _print_image_info(image)
    print("Analysis: not run (inspect only)")


def handle_vision(args: argparse.Namespace, settings: Settings) -> int:
    service = VisionService(settings)
    command = args.vision_command

    if command == "inspect":
        images = _collect_images(args, settings, service)
        status = service.provider_status()
        if args.json:
            print(
                json.dumps(
                    {
                        "provider": status.to_dict(),
                        "images": [image.info.to_dict() for image in images],
                        "analysis_status": "not_analyzed",
                        "note": "inspect only; no vision provider was called",
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            _print_inspection(service, images)
        return 0

    if command == "analyze":
        images = _collect_images(args, settings, service)
        report = service.analyze(images, prompt=args.prompt, output=args.output)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(report.to_markdown())
        return 0

    if command == "compare":
        reference = service.load_images([args.reference], source="file")[0]
        generated = service.load_images([args.generated], source="file")[0]
        report = service.compare(
            reference, generated, prompt=args.prompt, output=args.output
        )
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(report.to_markdown())
        return 0

    if command == "report":
        report = service.latest_report(args.path)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(report.to_markdown())
        return 0

    raise argparse.ArgumentError(None, f"unknown vision command: {command}")
