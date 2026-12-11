"""CLI entry point for the local mobile control server."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from mcai.config import Settings
from mcai.errors import MobileError

from .server import MobileServer
from .service import MobileService


def register_mobile_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "mobile",
        help="serve the authenticated mobile control interface",
    )
    sub = parser.add_subparsers(dest="mobile_command", required=True)
    serve = sub.add_parser("serve", help="start the mobile control server")
    serve.add_argument(
        "--project",
        type=Path,
        default=None,
        help="trusted Minecraft mod project directory (default: mobile.project_root)",
    )
    serve.add_argument(
        "--host",
        default=None,
        help="bind IP address (default: mobile.host; loopback unless LAN is enabled)",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=None,
        help="bind port (default: mobile.port)",
    )
    serve.add_argument(
        "--allow-lan",
        action="store_true",
        help="explicitly allow a non-loopback bind; authentication is still required",
    )


def handle_mobile(args: argparse.Namespace, settings: Settings) -> int:
    if args.mobile_command != "serve":
        raise MobileError(f"unknown mobile command: {args.mobile_command}")

    mobile = settings.mobile
    updates: dict[str, object] = {}
    if args.host is not None:
        updates["host"] = args.host
    if args.port is not None:
        updates["port"] = args.port
    if args.allow_lan:
        updates["allow_lan"] = True
    if updates:
        mobile = replace(mobile, **updates)
        settings = replace(settings, mobile=mobile)

    project_root = args.project or mobile.project_root
    service = MobileService(settings, project_root=project_root)
    server = MobileServer(settings, service)
    print(f"mcai mobile listening at {server.url}", flush=True)
    print(f"project: {service.project.root}", flush=True)
    print(
        f"authentication token environment: {mobile.auth_token_env} "
        "(value is never displayed)",
        flush=True,
    )
    print(
        f"LAN permission: enabled; bind host {mobile.host}"
        if mobile.allow_lan
        else "LAN mode: disabled (loopback only)",
        flush=True,
    )
    print("press Ctrl+C to stop", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nmcai mobile stopping", flush=True)
    finally:
        server.close()
    return 0
