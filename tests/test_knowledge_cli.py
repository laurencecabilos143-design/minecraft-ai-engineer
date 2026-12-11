"""Integration tests for the knowledge CLI."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mcai.cli import main


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (
            b"<html><head><title>Local Docs</title></head><body>"
            b"<p>biome terrain documentation</p></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def local_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/docs"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_knowledge_init(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    assert main(["knowledge", "--db", str(db), "init"]) == 0
    out = capsys.readouterr().out
    assert "knowledge database ready" in out
    assert db.is_file()


def test_knowledge_add_file_and_search(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(
        "configured feature then placed feature then biome modifier",
        encoding="utf-8",
    )
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-file",
            str(transcript),
            "--title",
            "Worldgen Tutorial",
            "--version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--verification",
            "unverified",
        ]
    )
    assert code == 0
    assert "indexed 1 document" in capsys.readouterr().out

    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "search",
            "configured feature",
            "--version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--json",
        ]
    )
    assert code == 0
    results = json.loads(capsys.readouterr().out)
    assert results
    assert results[0]["title"] == "Worldgen Tutorial"
    assert results[0]["verification"] == "unverified"
    assert results[0]["minecraft_version"] == "1.21.1"
    assert results[0]["url"].startswith("file://")


def test_knowledge_search_empty(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    assert main(["knowledge", "--db", str(db), "search", "biome"]) == 0
    assert "no results" in capsys.readouterr().out


def test_knowledge_stats_and_sources_json(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("biome terrain", encoding="utf-8")
    assert main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-file",
            str(transcript),
            "--version",
            "1.20.1",
            "--loader",
            "forge",
        ]
    ) == 0
    capsys.readouterr()

    assert main(["knowledge", "--db", str(db), "stats", "--json"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["sources"] == 1
    assert stats["by_version"] == {"1.20.1": 1}

    assert main(["knowledge", "--db", str(db), "sources", "--json"]) == 0
    sources = json.loads(capsys.readouterr().out)
    assert len(sources) == 1
    assert sources[0]["loader"] == "forge"
    assert sources[0]["chunk_count"] > 0


def test_knowledge_add_youtube_with_transcript_file(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    transcript = tmp_path / "youtube.txt"
    transcript.write_text("custom tree tutorial transcript", encoding="utf-8")
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-youtube",
            "https://www.youtube.com/watch?v=abcdefghijk",
            "--transcript-file",
            str(transcript),
            "--title",
            "Custom Tree",
            "--channel",
            "Example Channel",
            "--version",
            "1.21.1",
            "--loader",
            "neoforge",
        ]
    )
    assert code == 0
    assert "indexed 1 document" in capsys.readouterr().out


def test_knowledge_add_web_with_local_server(tmp_path, local_server, capsys):
    db = tmp_path / "knowledge.db"
    config = tmp_path / "mcai.toml"
    config.write_text(
        "[knowledge]\n"
        'allowed_domains = ["127.0.0.1"]\n'
        "request_delay_seconds = 0\n"
        f'cache_dir = "{tmp_path / "cache"}"\n',
        encoding="utf-8",
    )
    code = main(
        [
            "--config",
            str(config),
            "knowledge",
            "--db",
            str(db),
            "add-web",
            local_server,
            "--title",
            "Local Docs",
            "--source-type",
            "wiki",
            "--version",
            "1.21.1",
            "--loader",
            "neoforge",
        ]
    )
    assert code == 0
    assert "indexed 1 document" in capsys.readouterr().out

    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "search",
            "biome",
            "--version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--json",
        ]
    )
    assert code == 0
    results = json.loads(capsys.readouterr().out)
    assert results
    assert results[0]["title"] == "Local Docs"
    assert results[0]["source_type"] == "wiki"
    assert results[0]["url"] == local_server


def test_knowledge_add_web_rejects_unlisted_domain(tmp_path, local_server, capsys):
    db = tmp_path / "knowledge.db"
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-web",
            local_server,
            "--source-type",
            "wiki",
        ]
    )
    assert code == 2
    assert "allowed_domains" in capsys.readouterr().err


def test_knowledge_add_file_missing_returns_2(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-file",
            str(tmp_path / "missing.txt"),
        ]
    )
    assert code == 2
    assert "error:" in capsys.readouterr().err


def test_knowledge_bootstrap_unknown_filter_returns_2(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "bootstrap",
            "--only",
            "definitely-not-a-real-source",
        ]
    )
    assert code == 2
    assert "no catalog sources matched" in capsys.readouterr().err
