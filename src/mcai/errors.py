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


class VisionError(McaiError):
    """Raised when visual analysis cannot be validated, performed, or reported."""


class ImageValidationError(VisionError):
    """Raised when an image is missing, unsupported, oversized, or malformed."""


class VisionProviderError(VisionError):
    """Raised when a vision provider fails or returns unusable output."""


class VisionUnavailable(VisionError):
    """Raised when no usable vision provider is configured."""


class ImprovementError(McaiError):
    """Raised when an improvement plan, proposal, or loop cannot proceed safely."""


class ImprovementUnavailable(ImprovementError):
    """Raised when a required improvement dependency is unavailable."""


class MobileError(McaiError):
    """Raised when the mobile control server cannot start or serve a request."""
