"""Minecraft screenshot inspection, scene analysis, and reference comparison."""

from .factory import (
    VisionProviderStatus,
    create_vision_provider,
    vision_provider_status,
)
from .images import ImageInfo, LoadedImage, inspect_image_bytes, load_image, load_images
from .provider import VisionProvider, VisionTransport
from .report import VisionComparison, VisionReport
from .runtime import (
    RuntimeScreenshot,
    load_runtime_images,
    runtime_screenshots_for_project,
    runtime_screenshots_from_dir,
)
from .scene import (
    SCENE_CATEGORIES,
    SceneAnalysis,
    SceneObservation,
    VisualDifference,
    VisualGuess,
    VisualProblem,
)
from .service import VisionService

__all__ = [
    "ImageInfo",
    "LoadedImage",
    "RuntimeScreenshot",
    "SCENE_CATEGORIES",
    "SceneAnalysis",
    "SceneObservation",
    "VisionComparison",
    "VisionProvider",
    "VisionProviderStatus",
    "VisionReport",
    "VisionService",
    "VisionTransport",
    "VisualDifference",
    "VisualGuess",
    "VisualProblem",
    "create_vision_provider",
    "inspect_image_bytes",
    "load_image",
    "load_images",
    "load_runtime_images",
    "runtime_screenshots_for_project",
    "runtime_screenshots_from_dir",
    "vision_provider_status",
]
