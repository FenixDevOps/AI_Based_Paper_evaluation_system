"""Unit tests for ocr.image_processing."""

from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from ocr.image_processing import (
    ImageProcessingError,
    PreprocessConfig,
    apply_thresholding,
    assess_image_quality,
    deskew_image,
    enhance_contrast_clahe,
    load_image,
    preprocess_document,
    reduce_noise,
    resize_image,
    sharpen_image,
    to_grayscale,
)


def _create_text_image(path: Path, size=(900, 400), text="Q1: Explain DBMS.", blur=False, angle=0.0):
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 32)
    except OSError:
        font = ImageFont.load_default()
    draw.text((40, 80), text, fill="black", font=font)
    draw.text((40, 160), "Answer: DBMS manages structured data.", fill="black", font=font)
    if angle != 0.0:
        img = img.rotate(angle, expand=True, fillcolor="white")
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    if blur:
        arr = cv2.GaussianBlur(arr, (9, 9), 3.0)
    ok, buf = cv2.imencode(path.suffix, arr)
    assert ok
    path.write_bytes(buf.tobytes())
    return path


class TestImageLoadingAndValidation:
    def test_loads_jpg_jpeg_png(self, tmp_path: Path):
        for ext in (".jpg", ".jpeg", ".png"):
            p = _create_text_image(tmp_path / f"sample{ext}")
            arr = load_image(p)
            assert isinstance(arr, np.ndarray)
            assert arr.shape[0] > 0 and arr.shape[1] > 0

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(ImageProcessingError, match="not found"):
            load_image(tmp_path / "does_not_exist.png")

    def test_unsupported_extension_raises(self, tmp_path: Path):
        p = tmp_path / "notes.txt"
        p.write_text("hello", encoding="utf-8")
        with pytest.raises(ImageProcessingError, match="Unsupported image format"):
            load_image(p)

    def test_corrupted_image_raises(self, tmp_path: Path):
        p = tmp_path / "broken.png"
        p.write_bytes(b"not a valid png file payload")
        with pytest.raises(ImageProcessingError, match="Corrupted or invalid"):
            load_image(p)

    def test_empty_file_raises(self, tmp_path: Path):
        p = tmp_path / "empty.jpg"
        p.write_bytes(b"")
        with pytest.raises(ImageProcessingError, match="empty"):
            load_image(p)


class TestTransformsAndQuality:
    def test_resize_preserves_aspect_ratio_for_large_and_small(self):
        large = np.full((1500, 3000, 3), 255, dtype=np.uint8)
        resized_l, did_l = resize_image(large, max_dimension=1500)
        assert did_l is True
        assert max(resized_l.shape[:2]) == 1500
        assert abs((resized_l.shape[1] / resized_l.shape[0]) - 2.0) < 0.05

        small = np.full((150, 300, 3), 255, dtype=np.uint8)
        resized_s, did_s = resize_image(small, min_dimension=600, upscale_small=True)
        assert did_s is True
        assert max(resized_s.shape[:2]) == 600

    def test_grayscale_and_enhancements(self, tmp_path: Path):
        p = _create_text_image(tmp_path / "enh.png")
        img = load_image(p)
        gray = to_grayscale(img)
        assert gray.ndim == 2

        for method in ("gaussian", "median", "bilateral", "auto"):
            out, used = reduce_noise(gray, method=method)
            assert out.shape == gray.shape
            assert used in ("gaussian", "median", "bilateral")

        clahe = enhance_contrast_clahe(gray)
        assert clahe.shape == gray.shape

        sharp = sharpen_image(gray)
        assert sharp.shape == gray.shape

        for mode in ("adaptive", "otsu"):
            th = apply_thresholding(gray, mode=mode)
            assert th.shape == gray.shape
            assert set(np.unique(th)).issubset({0, 255})

    def test_blank_image_detected_without_enhancement(self, tmp_path: Path):
        p = tmp_path / "blank.png"
        ok, buf = cv2.imencode(".png", np.full((400, 600, 3), 255, dtype=np.uint8))
        assert ok
        p.write_bytes(buf.tobytes())
        res = preprocess_document(p)
        assert res.quality.is_blank is True
        assert "blank_image_detected_no_enhancement" in res.steps_applied

    def test_blurry_image_flagged_and_sharpened(self, tmp_path: Path):
        p = _create_text_image(tmp_path / "blur.png", blur=True)
        res = preprocess_document(p)
        assert res.quality.is_blurry is True
        assert "sharpen" in res.steps_applied

    def test_rotated_image_deskewed(self, tmp_path: Path):
        p = _create_text_image(tmp_path / "rot.png", size=(1000, 500), angle=6.0)
        res = preprocess_document(p, config=PreprocessConfig(deskew=True))
        assert abs(res.quality.estimated_skew_angle) > 1.0
        assert any(s.startswith("deskew(") for s in res.steps_applied)

    def test_low_resolution_image_flagged_and_upscaled(self, tmp_path: Path):
        p = _create_text_image(tmp_path / "lowres.png", size=(320, 180))
        res = preprocess_document(p)
        assert res.quality.is_low_resolution is True
        assert any(s.startswith("resize(") for s in res.steps_applied)
        assert res.original_image.shape[1] == 320
