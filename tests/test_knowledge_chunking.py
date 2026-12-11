"""Tests for deterministic chunking."""

from __future__ import annotations

import pytest

from mcai.knowledge.chunking import chunk_text


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\t ") == []


def test_short_text_is_one_chunk():
    assert chunk_text("A biome is a region.", chunk_size=100, overlap=10) == [
        "A biome is a region."
    ]


def test_long_text_chunks_are_bounded_and_start_at_words():
    text = " ".join(f"word{i}" for i in range(300))
    chunks = chunk_text(text, chunk_size=120, overlap=30)
    assert len(chunks) > 1
    assert all(len(chunk) <= 120 for chunk in chunks)
    assert all(chunk.startswith("word") for chunk in chunks)
    assert all(chunk.strip() for chunk in chunks)


def test_chunks_overlap_and_are_deterministic():
    text = " ".join(f"token{i}" for i in range(200))
    first = chunk_text(text, chunk_size=100, overlap=25)
    second = chunk_text(text, chunk_size=100, overlap=25)
    assert first == second
    assert first[0][-15:] in first[1]


def test_paragraph_boundaries_are_preferred():
    text = ("A" * 80) + "\n\n" + ("B" * 80) + "\n\n" + ("C" * 80)
    chunks = chunk_text(text, chunk_size=100, overlap=10)
    assert any(chunk.startswith("A") for chunk in chunks)
    assert any(chunk.startswith("B") or "\nB" in chunk for chunk in chunks)


@pytest.mark.parametrize(
    ("chunk_size", "overlap"),
    [(0, 0), (10, 10), (10, 11), (10, -1)],
)
def test_invalid_chunk_settings_raise(chunk_size, overlap):
    with pytest.raises(ValueError):
        chunk_text("some text", chunk_size=chunk_size, overlap=overlap)
