"""Deterministic character-based chunking with overlap."""

from __future__ import annotations

from .cleaning import normalize_whitespace

_BOUNDARY_MARKERS = ("\n\n", "\n", ". ", "? ", "! ", "; ")


def _find_boundary(text: str, lower: int, upper: int) -> int:
    """Find a natural break at or before upper, but no earlier than lower."""
    for marker in _BOUNDARY_MARKERS:
        index = text.rfind(marker, lower, upper)
        if index != -1:
            return index + len(marker)
    index = text.rfind(" ", lower, upper)
    if index != -1:
        return index + 1
    return upper


def chunk_text(
    text: str,
    *,
    chunk_size: int = 1200,
    overlap: int = 200,
) -> list[str]:
    """Split text into overlapping chunks of at most chunk_size characters."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    normalized = normalize_whitespace(text)
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: list[str] = []
    start = 0
    length = len(normalized)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            boundary_floor = start + max(1, int(chunk_size * 0.6))
            end = _find_boundary(normalized, boundary_floor, end)
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        next_start = max(end - overlap, start + 1)
        while next_start < length and not normalized[next_start - 1].isspace():
            next_start += 1
        while next_start < length and normalized[next_start].isspace():
            next_start += 1
        start = next_start
    return chunks
