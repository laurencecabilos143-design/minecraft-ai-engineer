"""Tests for image loading, validation, and safe metadata."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcai.config import VisionSettings
from mcai.errors import ImageValidationError
from mcai.vision.images import load_image, load_images

from vision_helpers import write_jpeg, write_png


def test_loads_png_and_jpeg_from_headers(tmp_path):
    png = write_png(tmp_path / "scene.png", 64, 48)
    jpeg = write_jpeg(tmp_path / "reference.jpg", 80, 60)
    settings = VisionSettings()

    png_image = load_image(png, settings)
    jpeg_image = load_image(jpeg, settings)

    assert png_image.info.format == "png"
    assert png_image.info.mime_type == "image/png"
    assert (png_image.info.width, png_image.info.height) == (64, 48)
    assert jpeg_image.info.format == "jpeg"
    assert jpeg_image.info.mime_type == "image/jpeg"
    assert (jpeg_image.info.width, jpeg_image.info.height) == (80, 60)
    assert len(png_image.info.sha256) == 64
    assert png_image.info.metadata_note.startswith("Format and dimensions")


def test_format_is_detected_from_content_not_extension(tmp_path):
    path = tmp_path / "actually-a-png.dat"
    path.write_bytes(write_png(tmp_path / "source.png").read_bytes())

    image = load_image(path, VisionSettings())

    assert image.info.format == "png"
    assert image.info.name == "actually-a-png.dat"


def test_safe_name_strips_control_characters(tmp_path):
    path = tmp_path / "bad\nname.png"
    write_png(path)

    image = load_image(path, VisionSettings())

    assert "\n" not in image.info.name
    assert image.info.name == "bad_name.png"


def test_rejects_missing_empty_and_unsupported_images(tmp_path):
    settings = VisionSettings()
    with pytest.raises(ImageValidationError, match="not found"):
        load_image(tmp_path / "missing.png", settings)

    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    with pytest.raises(ImageValidationError, match="empty"):
        load_image(empty, settings)

    text = tmp_path / "fake.png"
    text.write_bytes(b"this is not an image")
    with pytest.raises(ImageValidationError, match="unsupported"):
        load_image(text, settings)


def test_rejects_truncated_png_and_jpeg(tmp_path):
    settings = VisionSettings()
    png = tmp_path / "truncated.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8)
    with pytest.raises(ImageValidationError, match="truncated"):
        load_image(png, settings)

    jpeg = tmp_path / "truncated.jpg"
    jpeg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10")
    with pytest.raises(ImageValidationError, match="frame header"):
        load_image(jpeg, settings)


def test_rejects_byte_and_pixel_limits(tmp_path):
    path = write_png(tmp_path / "scene.png", 64, 48)
    with pytest.raises(ImageValidationError, match="bytes"):
        load_image(path, replace(VisionSettings(), max_image_bytes=20))
    with pytest.raises(ImageValidationError, match="pixels"):
        load_image(path, replace(VisionSettings(), max_image_pixels=100))
    with pytest.raises(ImageValidationError, match="minimum dimension"):
        load_image(path, replace(VisionSettings(), min_image_dimension=64))


def test_rejects_too_many_images_before_loading_all(tmp_path):
    paths = []
    for index in range(3):
        paths.append(write_png(tmp_path / f"scene-{index}.png"))
    settings = replace(VisionSettings(), max_images=2)

    with pytest.raises(ImageValidationError, match="max_images"):
        load_images(paths, settings)


def test_embedded_metadata_is_not_used_for_dimensions_or_names(tmp_path):
    path = tmp_path / "scene.png"
    path.write_bytes(
        write_png(tmp_path / "source.png").read_bytes()
        + b"EXIF\x00\x00../../etc/passwd\x00width=9999\x00height=9999"
    )
    image = load_image(path, VisionSettings())

    assert image.info.name == "scene.png"
    assert (image.info.width, image.info.height) == (64, 48)
    assert "EXIF" in image.info.metadata_note
