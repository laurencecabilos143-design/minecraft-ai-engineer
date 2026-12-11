"""Tests for web, GitHub, YouTube, and local-file connectors."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mcai.errors import ConnectorError
from mcai.knowledge.connectors import (
    FileCache,
    FileConnector,
    GitHubClient,
    GitHubConnector,
    WebConnector,
    YouTubeTranscriptConnector,
    extract_video_id,
)
from mcai.knowledge.connectors.web import HttpResponse
from mcai.knowledge.models import Loader, SourceSpec, SourceType, Verification

FIXED = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


def spec(url: str, **overrides) -> SourceSpec:
    values = {
        "url": url,
        "source_type": SourceType.WIKI,
        "title": "",
        "publisher": "",
        "minecraft_version": "1.21.1",
        "loader": Loader.NEOFORGE,
        "verification": Verification.COMMUNITY,
        "metadata": {},
    }
    values.update(overrides)
    return SourceSpec(**values)


# ---------------------------------------------------------------------------
# Local HTTP server for the real urllib path
# ---------------------------------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/html":
            body = (
                b"<html><head><title>Biome Docs</title></head><body>"
                b"<h1>Biomes</h1><p>Custom biome terrain.</p>"
                b"<script>bad()</script></body></html>"
            )
            status, content_type = 200, "text/html; charset=utf-8"
        elif self.path == "/plain":
            body, status, content_type = b"Plain biome text", 200, "text/plain"
        elif self.path == "/large":
            body, status, content_type = b"x" * 1000, 200, "text/plain"
        elif self.path == "/binary":
            body, status, content_type = b"\x00\x01\x02", 200, "application/octet-stream"
        else:
            body, status, content_type = b"not found", 404, "text/plain"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def http_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def web_connector(**overrides) -> WebConnector:
    values = {
        "allowed_domains": ("127.0.0.1",),
        "user_agent": "mcai-test/0.1",
        "timeout_seconds": 5.0,
        "max_bytes": 10_000,
        "delay_seconds": 0.0,
        "clock": lambda: FIXED,
    }
    values.update(overrides)
    return WebConnector(**values)


def test_web_connector_fetches_and_cleans_html(http_server):
    docs = web_connector().fetch(spec(f"{http_server}/html"))
    assert len(docs) == 1
    doc = docs[0]
    assert doc.title == "Biome Docs"
    assert "Custom biome terrain." in doc.content
    assert "bad()" not in doc.content
    assert doc.metadata["status"] == 200
    assert doc.metadata["domain"] == "127.0.0.1"
    assert doc.metadata["cache_hit"] is False
    assert doc.retrieved_at == FIXED


def test_web_connector_plain_text(http_server):
    doc = web_connector().fetch(spec(f"{http_server}/plain"))[0]
    assert doc.content == "Plain biome text"


def test_web_connector_rejects_unlisted_domain(http_server):
    with pytest.raises(ConnectorError, match="allowed_domains"):
        web_connector(allowed_domains=("example.com",)).fetch(spec(f"{http_server}/html"))


def test_web_connector_rejects_non_http_url():
    with pytest.raises(ConnectorError, match="http or https"):
        web_connector().fetch(spec("file:///tmp/page.html"))


def test_web_connector_rejects_binary_content(http_server):
    with pytest.raises(ConnectorError, match="unsupported content type"):
        web_connector().fetch(spec(f"{http_server}/binary"))


def test_web_connector_truncates_large_body(http_server):
    doc = web_connector(max_bytes=10).fetch(spec(f"{http_server}/large"))[0]
    assert doc.metadata["truncated"] is True
    assert doc.content == "x" * 10


def test_web_connector_404_raises(http_server):
    with pytest.raises(ConnectorError, match="HTTP 404"):
        web_connector().fetch(spec(f"{http_server}/missing"))


class _CountingClient:
    def __init__(self, response: HttpResponse) -> None:
        self.response = response
        self.calls = 0

    def get(self, url: str, *, timeout: float, max_bytes: int) -> HttpResponse:
        self.calls += 1
        return self.response


def test_web_connector_uses_cache(tmp_path):
    response = HttpResponse(
        url="https://docs.example.com/page",
        status=200,
        headers={"content-type": "text/html; charset=utf-8"},
        body=b"<html><head><title>Cached</title></head><body>cached biome</body></html>",
    )
    client = _CountingClient(response)
    connector = WebConnector(
        allowed_domains=("docs.example.com",),
        user_agent="test",
        client=client,
        cache=FileCache(tmp_path / "cache", ttl_seconds=3600),
        clock=lambda: FIXED,
    )
    first = connector.fetch(spec("https://docs.example.com/page"))[0]
    second = connector.fetch(spec("https://docs.example.com/page"))[0]
    assert client.calls == 1
    assert first.metadata["cache_hit"] is False
    assert second.metadata["cache_hit"] is True
    assert second.content == "cached biome"


def test_web_connector_refresh_bypasses_cache(tmp_path):
    response = HttpResponse(
        url="https://docs.example.com/page",
        status=200,
        headers={"content-type": "text/plain"},
        body=b"fresh biome",
    )
    client = _CountingClient(response)
    connector = WebConnector(
        allowed_domains=("docs.example.com",),
        user_agent="test",
        client=client,
        cache=FileCache(tmp_path / "cache", ttl_seconds=3600),
        clock=lambda: FIXED,
    )
    connector.fetch(spec("https://docs.example.com/page"))
    connector.fetch(
        spec("https://docs.example.com/page", metadata={"refresh": True})
    )
    assert client.calls == 2


def test_file_cache_expiry(tmp_path):
    cache = FileCache(tmp_path / "cache", ttl_seconds=1)
    response = HttpResponse(
        url="https://docs.example.com/page",
        status=200,
        headers={"content-type": "text/plain"},
        body=b"cached",
    )
    cache.put(response)
    assert cache.get(response.url) is not None
    body_path, _ = cache._paths(response.url)
    body_path.touch()
    import os

    os.utime(body_path, (0, 0))
    assert cache.get(response.url) is None


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------


def _github_transport():
    calls = []

    def transport(url: str, headers: dict[str, str]):
        calls.append((url, headers))
        if url.endswith("/repos/acme/mod"):
            return (
                200,
                {},
                json.dumps(
                    {
                        "default_branch": "main",
                        "license": {"spdx_id": "MIT"},
                    }
                ).encode(),
            )
        if "/git/trees/" in url:
            return (
                200,
                {},
                json.dumps(
                    {
                        "tree": [
                            {
                                "type": "blob",
                                "path": "src/main/java/Biome.java",
                                "size": 100,
                                "sha": "a",
                            },
                            {
                                "type": "blob",
                                "path": "src/main/java/Tree.java",
                                "size": 100,
                                "sha": "b",
                            },
                            {
                                "type": "blob",
                                "path": "src/main/resources/logo.png",
                                "size": 100,
                                "sha": "c",
                            },
                            {
                                "type": "blob",
                                "path": "build.gradle",
                                "size": 100,
                                "sha": "d",
                            },
                        ],
                        "truncated": False,
                    }
                ).encode(),
            )
        if "/contents/" in url:
            if "Biome.java" in url:
                return 200, {}, b"public class Biome {}"
            if "Tree.java" in url:
                return 200, {}, b"public class Tree {}"
            return 200, {}, b"plugins { id 'java' }"
        return 404, {}, b""

    return transport, calls


def github_spec(**metadata) -> SourceSpec:
    base = {
        "repo": "acme/mod",
        "ref": "main",
        "paths": ["src/main/java/"],
        "extensions": [".java"],
        "max_files": 2,
    }
    base.update(metadata)
    return spec(
        "https://github.com/acme/mod",
        source_type=SourceType.GITHUB,
        metadata=base,
    )


def test_github_connector_indexes_matching_java_files():
    transport, calls = _github_transport()
    connector = GitHubConnector(
        GitHubClient(token="secret-token", transport=transport),
        max_files=2,
        clock=lambda: FIXED,
    )
    docs = connector.fetch(github_spec())
    assert len(docs) == 2
    assert {doc.metadata["path"] for doc in docs} == {
        "src/main/java/Biome.java",
        "src/main/java/Tree.java",
    }
    assert all(doc.metadata["license"] == "MIT" for doc in docs)
    assert all(doc.publisher == "acme" for doc in docs)
    assert len({doc.url for doc in docs}) == 2
    assert all("/blob/main/src/main/java/" in doc.url for doc in docs)
    assert all("secret-token" not in doc.content for doc in docs)
    assert all("secret-token" not in json.dumps(doc.metadata) for doc in docs)
    assert any(
        headers.get("Authorization") == "Bearer secret-token"
        for _, headers in calls
    )
    assert all(doc.retrieved_at == FIXED for doc in docs)


def test_github_connector_works_without_token():
    transport, calls = _github_transport()
    connector = GitHubConnector(GitHubClient(transport=transport), max_files=2)
    connector.fetch(github_spec())
    assert all("Authorization" not in headers for _, headers in calls)


def test_github_connector_uses_default_branch_when_ref_missing():
    transport, calls = _github_transport()
    connector = GitHubConnector(GitHubClient(transport=transport), max_files=1)
    connector.fetch(github_spec(ref=None))
    assert any("/trees/main?recursive=1" in url for url, _ in calls)


def test_github_connector_no_matching_files_raises():
    transport, _ = _github_transport()
    connector = GitHubConnector(GitHubClient(transport=transport))
    with pytest.raises(ConnectorError, match="no matching text files"):
        connector.fetch(github_spec(paths=["does/not/exist/"]))


def test_github_connector_rejects_invalid_repo():
    transport, _ = _github_transport()
    connector = GitHubConnector(GitHubClient(transport=transport))
    with pytest.raises(ConnectorError, match="invalid GitHub repository"):
        connector.fetch(github_spec(repo="not-a-repo"))


# ---------------------------------------------------------------------------
# YouTube
# ---------------------------------------------------------------------------


def youtube_spec(**metadata) -> SourceSpec:
    base = {
        "channel": "Example Channel",
        "video_title": "Custom Biomes",
    }
    base.update(metadata)
    return spec(
        "https://www.youtube.com/watch?v=abcdefghijk",
        source_type=SourceType.YOUTUBE,
        title="Custom Biomes",
        publisher="Example Channel",
        verification=Verification.UNVERIFIED,
        metadata=base,
    )


def test_youtube_connector_reads_metadata_transcript():
    connector = YouTubeTranscriptConnector(clock=lambda: FIXED)
    doc = connector.fetch(
        youtube_spec(transcript="configured feature then placed feature")
    )[0]
    assert "configured feature" in doc.content
    assert doc.verification is Verification.UNVERIFIED
    assert doc.metadata["transcript_source"] == "metadata"
    assert doc.metadata["video_url"].startswith("https://www.youtube.com/watch")
    assert doc.retrieved_at == FIXED


def test_youtube_connector_reads_transcript_file(tmp_path):
    path = tmp_path / "transcript.txt"
    path.write_text("biome modifier adds features", encoding="utf-8")
    doc = YouTubeTranscriptConnector(clock=lambda: FIXED).fetch(
        youtube_spec(transcript_path=str(path))
    )[0]
    assert doc.content == "biome modifier adds features"
    assert doc.metadata["transcript_source"] == "file"
    assert doc.metadata["transcript_file"] == "transcript.txt"
    assert "transcript_path" not in doc.metadata


def test_youtube_connector_auto_fetcher_injection():
    def fetcher(video_id: str):
        assert video_id == "abcdefghijk"
        return "auto transcript about trees", {"language": "en", "segments": 1}

    doc = YouTubeTranscriptConnector(
        transcript_fetcher=fetcher, clock=lambda: FIXED
    ).fetch(youtube_spec())[0]
    assert doc.content == "auto transcript about trees"
    assert doc.metadata["transcript_source"] == "auto"
    assert doc.metadata["video_id"] == "abcdefghijk"


def test_youtube_connector_missing_transcript_raises():
    def fetcher(video_id: str):
        raise RuntimeError("blocked")

    with pytest.raises(ConnectorError, match="could not fetch YouTube transcript"):
        YouTubeTranscriptConnector(transcript_fetcher=fetcher).fetch(youtube_spec())


def test_extract_video_id_variants():
    assert extract_video_id("https://www.youtube.com/watch?v=abcdefghijk") == "abcdefghijk"
    assert extract_video_id("https://youtu.be/abcdefghijk") == "abcdefghijk"
    assert extract_video_id("https://www.youtube.com/shorts/abcdefghijk") == "abcdefghijk"
    with pytest.raises(ConnectorError):
        extract_video_id("https://example.com/watch?v=abcdefghijk")


# ---------------------------------------------------------------------------
# Local files
# ---------------------------------------------------------------------------


def test_file_connector_markdown(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("A biome is a region.", encoding="utf-8")
    doc = FileConnector(clock=lambda: FIXED).fetch(
        spec(path.as_uri(), source_type=SourceType.FILE)
    )[0]
    assert doc.content == "A biome is a region."
    assert doc.title == "notes.md"
    assert doc.metadata["path"] == str(path)


def test_file_connector_html_is_cleaned(tmp_path):
    path = tmp_path / "page.html"
    path.write_text(
        "<html><head><title>Page Title</title></head><body><p>biome text</p></body></html>",
        encoding="utf-8",
    )
    doc = FileConnector().fetch(
        spec(path.as_uri(), source_type=SourceType.FILE, title="")
    )[0]
    assert doc.title == "Page Title"
    assert doc.content == "biome text"


def test_file_connector_missing_file_raises(tmp_path):
    with pytest.raises(ConnectorError, match="file not found"):
        FileConnector().fetch(spec((tmp_path / "missing.md").as_uri()))


def test_file_connector_max_bytes(tmp_path):
    path = tmp_path / "large.txt"
    path.write_text("x" * 100, encoding="utf-8")
    with pytest.raises(ConnectorError, match="larger than max_download_bytes"):
        FileConnector(max_bytes=10).fetch(spec(path.as_uri()))


def test_file_connector_requires_path_or_file_url(tmp_path):
    with pytest.raises(ConnectorError, match=r"metadata\['path'\] or a file:// URL"):
        FileConnector().fetch(spec("https://example.com/file"))
