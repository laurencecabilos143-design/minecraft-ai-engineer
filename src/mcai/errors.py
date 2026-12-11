"""Shared exception types for the control plane."""

from __future__ import annotations


class McaiError(Exception):
    """Base class for all project-specific errors."""


class ConfigError(McaiError):
    """Raised when configuration is missing, malformed, or invalid."""


class ExecutionError(McaiError):
    """Raised when a command cannot be started or executed."""


class CommandRejected(ExecutionError):
    """Raised when a command violates the execution policy."""


class KnowledgeError(McaiError):
    """Raised for invalid knowledge records or storage operations."""


class ConnectorError(KnowledgeError):
    """Raised when a research source cannot be fetched or parsed."""


class EmbeddingError(KnowledgeError):
    """Raised when an embedding provider fails or is misconfigured."""


class LLMError(KnowledgeError):
    """Raised when an LLM provider fails or is misconfigured."""


class GroundingError(LLMError):
    """Raised when a generated answer violates grounding rules."""


class ProjectError(McaiError):
    """Raised when a project cannot be inspected or safely edited."""


class BuildError(McaiError):
    """Raised when a build cannot be configured, executed, or reported safely."""


class RuntimeFailure(McaiError):
    """Raised when an isolated runtime cannot be prepared, launched, or managed."""
