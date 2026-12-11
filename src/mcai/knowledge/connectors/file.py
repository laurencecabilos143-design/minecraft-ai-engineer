"""Ingest local documentation, transcripts, or source files."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

from mcai.errors import ConnectorError
from mcai.knowledge.cleaning import clean_html, clean_text
from mcai.knowledge.models import KnowledgeDocument, SourceSpec, utc_now

from .base import Connector


class FileConnector(Connector):
    """Read a local file and store it with explicit provenance."""

    def __init__(
        self,
        *,
        max_bytes: int = 5_000_000,
        clock=utc_now,
    ) -> None:
        self.max_bytes = max_bytes
        self._clock = clock

    def fetch(self, spec: SourceSpec) -> list[KnowledgeDocument]:
        path = self._resolve_path(spec)
        if not path.is_file():
            raise ConnectorError(f"file not found: {path}")
        if path.stat().st_size > self.max_bytes:
            raise ConnectorError(
                f"file is larger than max_download_bytes: {path} ({path.stat().st_size} bytes)"
            )

        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        suffix = path.suffix.lower()
        if suffix in {".html", ".htm"}:
            cleaned = clean_html(text)
            content = cleaned.text
            title = spec.title or cleaned.title or path.name
        else:
            content = clean_text(text)
            title = spec.title or path.name

        if not content:
            raise ConnectorError(f"file contains no readable text: {path}")

        metadata = {
            **spec.metadata,
            "path": str(path),
            "suffix": suffix,
            "size_bytes": len(raw),
        }
        return [
            KnowledgeDocument.from_spec(
                spec,
                content,
                title=title,
                metadata=metadata,
                retrieved_at=self._clock(),
            )
        ]

    @staticmethod
    def _resolve_path(spec: SourceSpec) -> Path:
        raw_path = spec.metadata.get("path")
        if raw_path:
            return Path(str(raw_path)).expanduser()
        parsed = urlparse(spec.url)
        if parsed.scheme != "file":
            raise ConnectorError(
                "file sources need metadata['path'] or a file:// URL"
            )
        return Path(unquote(parsed.path)).expanduser()
