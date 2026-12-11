"""Tests for HTML/text cleaning."""

from __future__ import annotations

from mcai.knowledge.cleaning import clean_html, clean_text, normalize_whitespace


def test_clean_html_extracts_title_and_skips_scripts():
    result = clean_html(
        """
        <html><head>
          <title>Biome &amp; World Generation</title>
          <script>alert('noise')</script>
          <style>.x { color: red; }</style>
        </head><body>
          <h1>Biomes</h1>
          <p>A biome is a region &amp; it has a climate.</p>
          <script>console.log('hidden')</script>
        </body></html>
        """
    )
    assert result.title == "Biome & World Generation"
    assert "A biome is a region & it has a climate." in result.text
    assert "alert" not in result.text
    assert "console.log" not in result.text
    assert "color: red" not in result.text


def test_clean_text_collapses_whitespace_and_preserves_paragraphs():
    text = "line one\r\n\r\nline two\t with   spaces\u00a0here"
    assert clean_text(text) == "line one\nline two with spaces here"


def test_clean_html_max_chars_truncates():
    result = clean_html("<p>" + ("word " * 100) + "</p>", max_chars=20)
    assert len(result.text) <= 20


def test_clean_html_handles_malformed_markup():
    result = clean_html("<p>unclosed <b>bold text")
    assert "unclosed" in result.text
    assert "bold text" in result.text


def test_normalize_whitespace_empty():
    assert normalize_whitespace("") == ""
    assert normalize_whitespace(" \n\t ") == ""
