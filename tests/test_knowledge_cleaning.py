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


def test_clean_html_skips_navigation_and_sidebar_boilerplate():
    result = clean_html(
        """
        <html><body>
          <header class="site-header">Docs version 1.20.1 | Navigation</header>
          <nav><a>Home</a><a>Biomes</a></nav>
          <main><h1>Biome definition</h1>
          <p>Biomes are stored in data/&lt;namespace&gt;/worldgen/biome.</p></main>
          <aside class="sidebar">On this page</aside>
          <footer>Built with MkDocs</footer>
        </body></html>
        """
    )
    assert "Biomes are stored" in result.text
    assert "Navigation" not in result.text
    assert "On this page" not in result.text
    assert "Built with MkDocs" not in result.text


def test_clean_html_keeps_article_inside_sidebar_wrapper():
    result = clean_html(
        """
        <html><body>
          <main class="wrapper sidebar-wrapper">
            <div class="sidebar-left sidebar-sticky">
              <nav><a>Home</a><a>Worldgen</a></nav>
            </div>
            <div class="sidebar-sticky-wrapper-content">
              <article class="docs-entry">
                <h1>Biome Modifiers</h1>
                <p>Biome modifiers can add placed features to biomes.</p>
              </article>
            </div>
          </main>
        </body></html>
        """
    )
    assert "Biome modifiers can add placed features to biomes." in result.text
    assert "Worldgen" not in result.text


def test_clean_html_removes_reader_boilerplate_lines():
    result = clean_html(
        """
        <html><body>
          <main>
            <a class="skip-link">Skip to main content</a>
            <p>Version: 1.21.1</p>
            <p>On this page</p>
            <p>Biomes are stored as JSON files.</p>
          </main>
        </body></html>
        """
    )
    assert "Biomes are stored as JSON files." in result.text
    assert "Skip to main content" not in result.text
    assert "Version: 1.21.1" not in result.text
    assert "On this page" not in result.text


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
