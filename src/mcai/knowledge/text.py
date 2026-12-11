"""Shared token, sentence, and prose-quality helpers for retrieval and answers."""

from __future__ import annotations

import re

TERM_RE = re.compile(r"[a-z0-9_]+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "create",
        "do", "does", "for", "from", "get", "how", "i", "if", "in", "is",
        "it", "make", "my", "need", "of", "on", "or", "register", "set",
        "should", "that", "the", "then", "there", "these", "this", "to",
        "use", "used", "using", "want", "what", "when", "where", "which",
        "with", "work", "works", "you", "your",
    }
)

CODE_CHARS = frozenset("{}[]();=<>/*\"|")
_HEX_COLOR_RE = re.compile(r"#[0-9a-f]{6}\b", re.IGNORECASE)
_HISTORY_RE = re.compile(r"\b\d{2}w\d{2}[a-z]\b", re.IGNORECASE)
_FUNCTION_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do",
        "for", "from", "has", "have", "if", "in", "is", "it", "not", "of",
        "on", "or", "that", "the", "their", "then", "this", "to", "was",
        "when", "which", "with", "you", "your",
    }
)

_BOILERPLATE_MARKERS = (
    "skip to main content",
    "jump to navigation",
    "jump to search",
    "homepage",
    "contributing to the docs",
    "forums navigation",
    "version:",
    "on this page",
    "table of contents",
    "built with mkdocs",
    "recommended section",
    "section to read",
    "edit | edit source",
    "previous",
    "next",
)


def stem(token: str) -> str:
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("ches", "shes", "sses", "xes", "zes")):
        return token[:-2]
    if token.endswith("s") and len(token) > 3 and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def terms(text: str) -> set[str]:
    return {
        stem(token)
        for token in TERM_RE.findall((text or "").lower())
        if token not in STOPWORDS and len(token) > 1
    }


def sentences(text: str) -> list[str]:
    normalized = " ".join((text or "").split())
    if not normalized:
        return []
    parts = [part.strip() for part in SENTENCE_RE.split(normalized) if part.strip()]
    return parts or [normalized]


def is_boilerplate(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in _BOILERPLATE_MARKERS)


def prose_quality(sentence: str) -> float:
    words = TERM_RE.findall(sentence.lower())
    if len(words) < 5:
        return 0.0
    code_ratio = sum(1 for char in sentence if char in CODE_CHARS) / max(1, len(sentence))
    quality = 1.0
    if code_ratio > 0.10:
        quality = 0.15
    elif code_ratio > 0.05:
        quality = 0.5
    if sentence.count(":") >= 4:
        quality *= 0.5
    if sentence.count("(") + sentence.count(")") > 6:
        quality *= 0.5
    if any(
        marker in sentence
        for marker in (
            "));",
            "::",
            "//",
            "->",
            "Codec.",
            "Builder.",
            "@Override",
            "@ApiStatus",
            "public ",
            "private ",
            "static ",
        )
    ):
        quality *= 0.15
    lowered = sentence.lower()
    if is_boilerplate(lowered):
        quality *= 0.05
    if _HISTORY_RE.search(sentence) or any(
        marker in lowered
        for marker in (
            "edit | edit source",
            "added experimental support",
            "functionality has been moved",
            "renamed the",
            "now when specifying",
        )
    ):
        quality *= 0.05
    if lowered.startswith(
        ("public ", "private ", "protected ", "static ", "final ", "@", "//", "/*", "*")
    ):
        quality *= 0.2
    if sentence.count("...") >= 2:
        quality *= 0.5
    if len(_HEX_COLOR_RE.findall(sentence)) >= 2:
        quality *= 0.05
    if sentence.count("|") >= 3:
        quality *= 0.2
    if lowered.startswith(("/ ", "] ")):
        quality *= 0.3
    raw_words = re.findall(r"[A-Za-z]+", sentence)
    if len(raw_words) >= 15:
        function_ratio = sum(
            word.lower() in _FUNCTION_WORDS for word in raw_words
        ) / len(raw_words)
        unique_ratio = len({word.lower() for word in raw_words}) / len(raw_words)
        capitalized = sum(1 for word in raw_words if word[0].isupper())
        if function_ratio < 0.08 and (unique_ratio > 0.5 or capitalized >= 8):
            quality *= 0.1
    return quality


def clip(text: str, limit: int = 420) -> str:
    if len(text) <= limit:
        return text
    clipped = text[: limit - 3].rsplit(" ", 1)[0].rstrip()
    return (clipped or text[: limit - 3]).rstrip() + "..."
