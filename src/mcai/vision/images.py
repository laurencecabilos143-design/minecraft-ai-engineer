"""Image loading, header validation, and provenance for visual analysis."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from mcai.config import VisionSettings
from mcai.errors import ImageValidationError

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8"
_JPEG_SOF_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ImageInfo:
    """Safe, reportable image metadata derived from the file header only."""

    path: str
    name: str
    format: str
    mime_type: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    source: str = "file"
    runtime_run_id: str | None = None
    role: str = "image"
    metadata_note: str = (
        "Format and dimensions were read from the image header. Embedded EXIF "
        "and other untrusted metadata were not used."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "format": self.format,
            "mime_type": self.mime_type,
            "width": self.width,
            "height": self.height,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "source": self.source,
            "runtime_run_id": self.runtime_run_id,
            "role": self.role,
            "metadata_note": self.metadata_note,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImageInfo":
        return cls(
            path=str(data.get("path", "")),
            name=str(data.get("name", "")),
            format=str(data.get("format", "")),
            mime_type=str(data.get("mime_type", "")),
            width=int(data.get("width", 0) or 0),
            height=int(data.get("height", 0) or 0),
            size_bytes=int(data.get("size_bytes", 0) or 0),
            sha256=str(data.get("sha256", "")),
            source=str(data.get("source", "file")),
            runtime_run_id=(
                str(data["runtime_run_id"]) if data.get("runtime_run_id") else None
            ),
            role=str(data.get("role", "image")),
            metadata_note=str(
                data.get(
                    "metadata_note",
                    "Format and dimensions were read from the image header. "
                    "Embedded EXIF and other untrusted metadata were not used.",
                )
            ),
        )


@dataclass(frozen=True)
class LoadedImage:
    """Validated image bytes and their safe metadata."""

    info: ImageInfo
    data: bytes


def _safe_name(path: Path) -> str:
    name = _CONTROL_RE.sub("_", path.name).strip()
    return name[:160] or "image"


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 33 or not data.startswith(_PNG_SIGNATURE):
        raise ImageValidationError("PNG image is truncated or missing its signature")
    if data[12:16] != b"IHDR":
        raise ImageValidationError("PNG image does not start with an IHDR chunk")
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    if width <= 0 or height <= 0:
        raise ImageValidationError("PNG image has invalid dimensions")
    return width, height


def _jpeg_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 4 or not data.startswith(_JPEG_SIGNATURE):
        raise ImageValidationError("JPEG image is truncated or missing its signature")
    index = 2
    while index + 1 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        while index < len(data) and data[index] == 0xFF:
            index += 1
        if index >= len(data):
            break
        marker = data[index]
        index += 1
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            continue
        if index + 2 > len(data):
            break
        segment_length = int.from_bytes(data[index:index + 2], "big")
        if segment_length < 2 or index + segment_length > len(data):
            break
        if marker in _JPEG_SOF_MARKERS:
            if segment_length < 7:
                raise ImageValidationError("JPEG frame header is too short")
            height = int.from_bytes(data[index + 3:index + 5], "big")
            width = int.from_bytes(data[index + 5:index + 7], "big")
            if width <= 0 or height <= 0:
                raise ImageValidationError("JPEG image has invalid dimensions")
            return width, height
        index += segment_length
    raise ImageValidationError("JPEG image has no supported frame header")


def inspect_image_bytes(
    data: bytes,
    *,
    name: str,
    max_bytes: int,
    max_pixels: int,
    min_dimension: int,
) -> tuple[str, str, int, int]:
    """Return ``(format, mime_type, width, height)`` after safe validation."""
    if not data:
        raise ImageValidationError(f"{name}: image is empty")
    if len(data) > max_bytes:
        raise ImageValidationError(
            f"{name}: image is {len(data)} bytes; limit is {max_bytes}"
        )
    if data.startswith(_PNG_SIGNATURE):
        image_format, mime_type = "png", "image/png"
        width, height = _png_dimensions(data)
    elif data.startswith(_JPEG_SIGNATURE):
        image_format, mime_type = "jpeg", "image/jpeg"
        width, height = _jpeg_dimensions(data)
    else:
        raise ImageValidationError(
            f"{name}: unsupported image format; expected PNG or JPEG"
        )
    if width < min_dimension or height < min_dimension:
        raise ImageValidationError(
            f"{name}: image is {width}x{height}; minimum dimension is {min_dimension}"
        )
    if width * height > max_pixels:
        raise ImageValidationError(
            f"{name}: image is {width * height} pixels; limit is {max_pixels}"
        )
    return image_format, mime_type, width, height


def load_image(
    path: str | Path,
    settings: VisionSettings,
    *,
    source: str = "file",
    runtime_run_id: str | None = None,
    display_path: str | None = None,
    role: str = "image",
) -> LoadedImage:
    """Read one image with size and header checks, without decoding pixels."""
    raw_path = Path(path).expanduser()
    try:
        resolved = raw_path.resolve(strict=True)
    except OSError as exc:
        raise ImageValidationError(f"image not found: {raw_path}") from exc
    if not resolved.is_file():
        raise ImageValidationError(f"image path is not a file: {raw_path}")
    try:
        size = resolved.stat().st_size
        if size > settings.max_image_bytes:
            raise ImageValidationError(
                f"{raw_path}: image is {size} bytes; limit is "
                f"{settings.max_image_bytes}"
            )
        with resolved.open("rb") as handle:
            data = handle.read(settings.max_image_bytes + 1)
    except ImageValidationError:
        raise
    except OSError as exc:
        raise ImageValidationError(f"cannot read image {raw_path}: {exc}") from exc
    if len(data) > settings.max_image_bytes:
        raise ImageValidationError(
            f"{raw_path}: image exceeds the {settings.max_image_bytes}-byte limit"
        )
    image_format, mime_type, width, height = inspect_image_bytes(
        data,
        name=str(raw_path),
        max_bytes=settings.max_image_bytes,
        max_pixels=settings.max_image_pixels,
        min_dimension=settings.min_image_dimension,
    )
    info = ImageInfo(
        path=display_path or str(raw_path),
        name=_safe_name(raw_path),
        format=image_format,
        mime_type=mime_type,
        width=width,
        height=height,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        source=source,
        runtime_run_id=runtime_run_id,
        role=role,
    )
    return LoadedImage(info=info, data=data)


def load_images(
    paths: Iterable[str | Path],
    settings: VisionSettings,
    *,
    source: str = "file",
    runtime_run_id: str | None = None,
) -> tuple[LoadedImage, ...]:
    path_items = tuple(paths)
    if not path_items:
        raise ImageValidationError("no images were provided")
    if len(path_items) > settings.max_images:
        raise ImageValidationError(
            f"{len(path_items)} images provided; vision.max_images is {settings.max_images}"
        )
    return tuple(
        load_image(
            path,
            settings,
            source=source,
            runtime_run_id=runtime_run_id,
        )
        for path in path_items
    )
