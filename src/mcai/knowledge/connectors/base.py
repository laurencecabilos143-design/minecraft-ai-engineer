"""Connector interface shared by all research sources."""

from __future__ import annotations

from abc import ABC, abstractmethod

from mcai.knowledge.models import KnowledgeDocument, SourceSpec


class Connector(ABC):
    """Fetch one or more documents for a source specification."""

    @abstractmethod
    def fetch(self, spec: SourceSpec) -> list[KnowledgeDocument]:
        raise NotImplementedError
