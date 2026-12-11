"""Ingest YouTube tutorial transcripts as unverified knowledge."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from mcai.errors import ConnectorError
from mcai.knowledge.cleaning import clean_text
from mcai.knowledge.models import KnowledgeDocument, SourceSpec, utc_now

from .base import Connector

TranscriptFetcher = Callable[[str], str | tuple[str, dict[str, Any]]]


def extract_video_id(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    candidate = ""
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
            parts = [part for part in parsed.path.split("/") if part]
            candidate = parts[1] if len(parts) > 1 else ""
    else:
        raise ConnectorError(
            "YouTube sources must use youtube.com, www.youtube.com, m.youtube.com, or youtu.be"
        )
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,}", candidate):
        raise ConnectorError(f"could not extract a YouTube video id from {url!r}")
    return candidate


class YouTubeTranscriptConnector(Connector):
    """Store a supplied transcript or fetch one if the optional library works."""

    def __init__(
        self,
        *,
        transcript_fetcher: TranscriptFetcher | None = None,
        clock=utc_now,
    ) -> None:
        self._transcript_fetcher = transcript_fetcher
        self._clock = clock

    def fetch(self, spec: SourceSpec) -> list[KnowledgeDocument]:
        transcript, metadata = self._load_transcript(spec)
        content = clean_text(transcript)
        if not content:
            raise ConnectorError("YouTube transcript is empty")

        title = spec.title or str(spec.metadata.get("video_title") or spec.url)
        publisher = spec.publisher or str(spec.metadata.get("channel") or "")
        merged_metadata = {
            key: value
            for key, value in spec.metadata.items()
            if key != "transcript_path"
        }
        merged_metadata.update(metadata)
        merged_metadata["video_url"] = spec.url
        if publisher:
            merged_metadata.setdefault("channel", publisher)
        doc_spec = replace(
            spec,
            publisher=publisher,
            metadata={
                key: value
                for key, value in spec.metadata.items()
                if key != "transcript_path"
            },
        )
        return [
            KnowledgeDocument.from_spec(
                doc_spec,
                content,
                title=title,
                metadata=merged_metadata,
                retrieved_at=self._clock(),
            )
        ]

    def _load_transcript(
        self, spec: SourceSpec
    ) -> tuple[str, dict[str, Any]]:
        transcript = spec.metadata.get("transcript")
        if isinstance(transcript, str) and transcript.strip():
            return transcript, {"transcript_source": "metadata"}

        transcript_path = spec.metadata.get("transcript_path")
        if transcript_path:
            path = Path(str(transcript_path)).expanduser()
            if not path.is_file():
                raise ConnectorError(f"transcript file not found: {path}")
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ConnectorError(f"cannot read transcript file {path}: {exc}") from exc
            return text, {
                "transcript_source": "file",
                "transcript_file": path.name,
            }

        return self._fetch_auto(spec.url)

    def _fetch_auto(self, url: str) -> tuple[str, dict[str, Any]]:
        video_id = extract_video_id(url)
        fetcher = self._transcript_fetcher or self._default_fetcher
        try:
            result = fetcher(video_id)
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError(
                f"could not fetch YouTube transcript for {video_id}: {exc}"
            ) from exc

        if isinstance(result, tuple):
            text, metadata = result
        else:
            text, metadata = result, {}
        if not isinstance(text, str) or not text.strip():
            raise ConnectorError(f"YouTube transcript for {video_id} is empty")
        merged = {"video_id": video_id, **metadata}
        merged.setdefault("transcript_source", "auto")
        return text, merged

    @staticmethod
    def _default_fetcher(video_id: str) -> tuple[str, dict[str, Any]]:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
        except ImportError as exc:
            raise ConnectorError(
                "youtube-transcript-api is not installed; supply a transcript file "
                "with --transcript-file or install the optional 'knowledge' extra"
            ) from exc

        try:
            if hasattr(YouTubeTranscriptApi, "fetch"):
                segments = YouTubeTranscriptApi().fetch(video_id, languages=["en"])
            else:
                segments = YouTubeTranscriptApi.get_transcript(
                    video_id, languages=["en"]
                )
        except Exception as exc:
            raise ConnectorError(
                f"YouTube blocked or failed the transcript request: {exc}"
            ) from exc

        parts: list[str] = []
        for segment in segments:
            if isinstance(segment, dict):
                parts.append(str(segment.get("text", "")))
            else:
                parts.append(str(getattr(segment, "text", "")))
        return " ".join(part for part in parts if part), {
            "language": "en",
            "segments": len(parts),
        }
