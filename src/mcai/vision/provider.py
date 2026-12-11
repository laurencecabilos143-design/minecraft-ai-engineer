"""Replaceable image-capable vision provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Sequence

from .images import LoadedImage

VisionTransport = Callable[[str, dict[str, str], bytes], tuple[int, bytes]]


class VisionProvider(ABC):
    """Minimal interface for an image-capable model."""

    name: str
    model: str

    @abstractmethod
    def analyze(
        self,
        images: Sequence[LoadedImage],
        prompt: str,
        *,
        max_tokens: int,
        temperature: float,
    ) -> str:
        """Return model text that should contain one JSON object."""
