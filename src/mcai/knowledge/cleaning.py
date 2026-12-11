"""Turn fetched HTML or plain text into clean, chunkable text."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser

_SKIP_TAGS = frozenset(
    {
        "script", "style", "noscript", "template", "svg", "canvas", "iframe",
        "nav", "header", "footer", "aside",
    }
)
_SKIP_ROLES = frozenset({"navigation", "banner", "contentinfo", "search"})
_SKIP_MARKERS = frozenset(
    {
        "nav", "navbar", "navigation", "nav-collapsible", "md-nav",
        "sidebar-left", "sidebar-right", "sidebar-nav", "sidebar-sticky",
        "md-sidebar", "menu", "toc", "toc-subitem", "breadcrumb",
        "footer", "site-header", "skip-link",
    }
)
_BOILERPLATE_LINE_RE = re.compile(
    r"^(?:"
    r"skip to (?:main )?content|on this page|navigation|docs:|"
    r"version: .*|this is documentation for .*|"
    r"for up-to-date documentation, see .*|built with .*mkdocs.*|"
    r"from minecraft wiki|jump to navigation|jump to search|history|"
    r"an interactive widget is being loaded.*|"
    r".*\[edit \| edit source\].*"
    r")$",
    re.IGNORECASE,
)
_VOID_TAGS = frozenset(
    {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }
)
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "section",
        "article",
        "main",
        "header",
        "footer",
        "nav",
        "aside",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "ul",
        "ol",
        "tr",
        "table",
        "pre",
        "blockquote",
        "br",
        "hr",
    }
)


@dataclass(frozen=True)
class CleanResult:
    title: str
    text: str


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._title_parts: list[str] = []
        self._text_parts: list[str] = []
        self._skip_depth = 0
        self._tag_stack: list[tuple[str, bool]] = []
        self._in_title = False

    @staticmethod
    def _is_skip_element(tag: str, attrs) -> bool:
        if tag in _SKIP_TAGS:
            return True
        attributes = {
            str(name).lower(): str(value or "").lower()
            for name, value in attrs
        }
        if attributes.get("hidden") is not None:
            return True
        if attributes.get("aria-hidden") == "true":
            return True
        if attributes.get("role") in _SKIP_ROLES:
            return True
        if tag in {"html", "body", "main", "article"}:
            return False
        marker = f"{attributes.get('class', '')} {attributes.get('id', '')}"
        tokens = set(re.split(r"\s+", marker.strip()))
        return bool(tokens & _SKIP_MARKERS)

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        is_skip = self._is_skip_element(tag, attrs)
        if tag not in _VOID_TAGS:
            self._tag_stack.append((tag, is_skip))
        if is_skip:
            self._skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
        elif tag in _BLOCK_TAGS and not self._skip_depth:
            self._text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag not in _VOID_TAGS and self._tag_stack:
            match = next(
                (
                    index
                    for index in range(len(self._tag_stack) - 1, -1, -1)
                    if self._tag_stack[index][0] == tag
                ),
                None,
            )
            if match is not None:
                popped = self._tag_stack[match:]
                del self._tag_stack[match:]
                self._skip_depth -= sum(1 for _name, skip in popped if skip)
        if tag == "title":
            self._in_title = False
        elif tag in _BLOCK_TAGS and not self._skip_depth:
            self._text_parts.append("\n")

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self._title_parts.append(data)
        else:
            self._text_parts.append(data)

    @property
    def title(self) -> str:
        return normalize_whitespace(" ".join(self._title_parts))

    @property
    def text(self) -> str:
        return normalize_whitespace("".join(self._text_parts))


def normalize_whitespace(text: str) -> str:
    """Collapse whitespace while preserving paragraph breaks."""
    if not text:
        return ""
    text = html.unescape(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t\f\v]+", " ", line).strip()
        if line and not _BOILERPLATE_LINE_RE.match(line):
            lines.append(line)
    return "\n".join(lines)


def _truncate(text: str, max_chars: int | None) -> str:
    if max_chars is not None and len(text) > max_chars:
        return text[:max_chars].rstrip()
    return text


def clean_html(markup: str, *, max_chars: int | None = None) -> CleanResult:
    """Extract title and readable text from HTML."""
    parser = _TextExtractor()
    try:
        parser.feed(markup or "")
        parser.close()
    except Exception:
        # Malformed HTML should not abort research; fall back to raw text.
        return CleanResult(title="", text=_truncate(normalize_whitespace(markup), max_chars))
    return CleanResult(
        title=parser.title,
        text=_truncate(parser.text, max_chars),
    )


def clean_text(text: str, *, max_chars: int | None = None) -> str:
    return _truncate(normalize_whitespace(text), max_chars)
