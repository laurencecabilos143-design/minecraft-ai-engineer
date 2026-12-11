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


def _add_doc(
    tmp_path,
    capsys,
    content,
    *,
    title="Doc",
    version="1.21.1",
    loader="neoforge",
    verification="verified",
):
    db = tmp_path / "knowledge.db"
    path = tmp_path / "doc.txt"
    path.write_text(content, encoding="utf-8")
    code = main(
        [
            "knowledge",
            "--db",
            str(db),
            "add-file",
            str(path),
            "--title",
            title,
            "--version",
            version,
            "--loader",
            loader,
            "--verification",
            verification,
        ]
    )
    assert code == 0
    capsys.readouterr()
    return db


def test_knowledge_embed_and_hybrid_search(tmp_path, capsys):
    db = _add_doc(tmp_path, capsys, "Biome modifiers add features to biomes.")
    assert main(["knowledge", "--db", str(db), "embed", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["added"] > 0
    assert payload["ready"] is True
    assert payload["provider"] == "local-hash"

    assert main(["knowledge", "--db", str(db), "stats", "--json"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["embeddings"] > 0
    assert stats["embedding_config"]["ready"] is True

    assert main(
        ["knowledge", "--db", str(db), "search", "biome", "--hybrid", "--json"]
    ) == 0
    results = json.loads(capsys.readouterr().out)
    assert results
    assert results[0]["retrieval"] == "hybrid"


def test_research_command_text_and_json(tmp_path, capsys):
    db = _add_doc(
        tmp_path,
        capsys,
        "Biome modifiers add placed features to biomes. "
        "Use a biome modifier to add features to a biome.",
    )
    code = main(
        [
            "research",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "## Key findings" in out
    assert "[1]" in out
    assert "file://" in out
    assert "Minecraft 1.21.1 | neoforge | verified" in out

    code = main(
        [
            "research",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["citations"]
    assert payload["minecraft_version"] == "1.21.1"
    assert payload["loader"] == "neoforge"
    assert payload["mode"] == "fts"


def test_research_requires_version_and_loader():
    with pytest.raises(SystemExit):
        main(["research", "How do I create a biome?"])


def test_research_insufficient_knowledge(tmp_path, capsys):
    db = tmp_path / "empty.db"
    code = main(
        [
            "research",
            "How do I create a custom dimension?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    assert "do not have enough stored" in capsys.readouterr().out


def test_research_verified_only_with_unverified_source(tmp_path, capsys):
    db = _add_doc(
        tmp_path,
        capsys,
        "A tutorial about custom biome features.",
        title="Tutorial",
        verification="unverified",
    )
    code = main(
        [
            "research",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--verified-only",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    assert "do not have enough stored" in capsys.readouterr().out


def test_research_loader_safety(tmp_path, capsys):
    db = tmp_path / "knowledge.db"
    for title, loader, content in (
        ("Forge Doc", "forge", "Forge biome modifiers add features to biomes."),
        ("Neo Doc", "neoforge", "NeoForge biome modifiers add features to biomes."),
    ):
        path = tmp_path / f"{loader}.txt"
        path.write_text(content, encoding="utf-8")
        assert main(
            [
                "knowledge",
                "--db",
                str(db),
                "add-file",
                str(path),
                "--title",
                title,
                "--version",
                "1.21.1",
                "--loader",
                loader,
                "--verification",
                "verified",
            ]
        ) == 0
        capsys.readouterr()

    code = main(
        [
            "research",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "Neo Doc" in out
    assert "Forge Doc" not in out


def test_knowledge_embed_disabled(tmp_path, capsys):
    config = tmp_path / "mcai.toml"
    config.write_text('[embeddings]\nprovider = "none"\n', encoding="utf-8")
    db = tmp_path / "knowledge.db"
    code = main(
        ["--config", str(config), "knowledge", "--db", str(db), "embed"]
    )
    assert code == 2
    assert "disabled" in capsys.readouterr().err


def test_ask_without_llm_returns_extractive_answer(tmp_path, capsys):
    db = _add_doc(
        tmp_path,
        capsys,
        "Biome modifiers add placed features to biomes. "
        "Use a biome modifier to add features to a biome.",
    )
    code = main(
        [
            "ask",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "## Key findings" in out
    assert "No LLM provider is configured" in out


def test_ask_extractive_json(tmp_path, capsys):
    db = _add_doc(tmp_path, capsys, "Biome modifiers add features to biomes.")
    code = main(
        [
            "ask",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--extractive",
            "--db",
            str(db),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["used_llm"] is False
    assert payload["citations"]
    assert "disabled" in payload["fallback_reason"]


def test_ask_missing_llm_credentials_falls_back(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("MCAI_TEST_MISSING_LLM_KEY", raising=False)
    db = _add_doc(tmp_path, capsys, "Biome modifiers add features to biomes.")
    config = tmp_path / "mcai.toml"
    config.write_text(
        "[llm]\n"
        'provider = "openai"\n'
        'base_url = "https://llm.example.com/v1"\n'
        'api_key_env = "MCAI_TEST_MISSING_LLM_KEY"\n',
        encoding="utf-8",
    )
    code = main(
        [
            "--config",
            str(config),
            "ask",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "MCAI_TEST_MISSING_LLM_KEY" in out
    assert "## Key findings" in out


def test_ask_uses_configured_provider(tmp_path, monkeypatch, capsys):
    db = _add_doc(tmp_path, capsys, "Biome modifiers add features to biomes.")

    class FakeProvider:
        name = "fake"
        model = "fake-model"

        def complete(self, messages, *, max_tokens, temperature):
            assert "Requested loader: neoforge" in messages[1].content
            return "Use a biome modifier to add features to a biome [1]."

    monkeypatch.setattr(
        "mcai.knowledge.cli.create_llm_provider", lambda settings: FakeProvider()
    )
    code = main(
        [
            "ask",
            "How do I add features to a biome?",
            "--minecraft-version",
            "1.21.1",
            "--loader",
            "neoforge",
            "--db",
            str(db),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["used_llm"] is True
    assert payload["provider"] == "fake"
    assert payload["mode"] == "llm (fake:fake-model)"
    assert "## Sources" in payload["answer"]


def test_ask_requires_version_and_loader():
    with pytest.raises(SystemExit):
        main(["ask", "How do I create a biome?"])
