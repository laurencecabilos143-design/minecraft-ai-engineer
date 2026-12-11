"""Attach cited knowledge-base research to build diagnostics."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from mcai.config import Settings
from mcai.errors import KnowledgeError
from mcai.knowledge.cli import build_research_service
from mcai.knowledge.store import KnowledgeStore

from .diagnostics import diagnostics_query
from .models import BuildReport


def research_build_report(
    report: BuildReport,
    *,
    settings: Settings,
    db_path: str | Path,
    limit: int = 3,
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    """Return cited research for the report's diagnostics, or warnings."""
    if not report.diagnostics:
        return None, ("No diagnostics are available to research.",)
    path = Path(db_path)
    if not path.exists():
        return None, (
            "Knowledge database not found; run `mcai knowledge bootstrap` or pass --db.",
        )
    query = diagnostics_query(report.diagnostics, limit=limit)
    if not query:
        return None, ("Could not build a research query from the diagnostics.",)
    version = report.minecraft_version if report.minecraft_version != "unknown" else "general"
    loader = report.loader if report.loader != "general" else "general"
    try:
        store = KnowledgeStore(path)
    except (KnowledgeError, OSError, sqlite3.Error) as exc:
        return None, (f"Could not open the knowledge database: {exc}",)
    try:
        service = build_research_service(store, settings)
        answer = service.research(
            query,
            minecraft_version=version,
            loader=loader,
            limit=limit,
            hybrid=True,
        )
    except (KnowledgeError, ValueError, OSError, sqlite3.Error) as exc:
        return None, (f"Research lookup failed: {exc}",)
    finally:
        store.close()
    data = answer.to_dict()
    data["diagnostic_query"] = query
    return data, ()
