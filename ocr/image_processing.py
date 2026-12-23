"""Image loading, quality assessment, and adaptive preprocessing for OCR.

Designed for scanned and photographed student answer sheets (printed and
handwritten). Retains the original image alongside the processed output so
the OCR engine can fall back when aggressive transforms hurt recognition.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

SUPPORTED_IMAGE_EXTENSIONS: Tuple[str, ...] = (".jpg", ".jpeg", ".png")


class ImageProcessingError(ValueError):
    """Raised when an image file is missing, unsupported, empty, or corrupted."""


@dataclass(frozen=True)
class PreprocessConfig:
    """Configurable preprocessing pipeline options.

    Note: ``threshold_mode`` defaults to ``"none"`` because binarization can
    degrade faint or cursive handwriting in EasyOCR. Set to ``"adaptive"`` or
    ``"otsu"`` explicitly when processing high-contrast noisy printed scans.
    """

    max_dimension: int = 2000
    min_dimension: int = 600
    upscale_small: bool = True
    convert_grayscale: bool = True
    denoise_method: str = "auto"  # "none", "gaussian", "median", "bilateral", "auto"
    enhance_contrast: bool = True
    clahe_clip_limit: float = 2.0
    brightness_delta: float = 0.0
    contrast_alpha: float = 1.0
    threshold_mode: str = "none"  # "none", "adaptive", "otsu"
    sharpen: bool = False
    deskew: bool = True
    deskew_max_angle: float = 15.0
    deskew_min_angle: float = 0.5


@dataclass
class ImageQualityMetrics:
    """Measured visual quality diagnostics used to select safe preprocessing."""

    width: int
    height: int
    channels: int
    blur_score: float
    mean_brightness: float
    contrast_std: float
    estimated_skew_angle: float
    is_blank: bool
    is_low_resolution: bool
    is_blurry: bool

    def to_dict(self) -> Dict[str, object]:
        return {
            "width": self.width,
            "height": self.height,
            "channels": self.channels,
            "blur_score": round(self.blur_score, 2),
            "mean_brightness": round(self.mean_brightness, 2),
            "contrast_std": round(self.contrast_std, 2),
            "estimated_skew_angle": round(self.estimated_skew_angle, 2),
            "is_blank": self.is_blank,
            "is_low_resolution": self.is_low_resolution,
            "is_blurry": self.is_blurry,
        }


@dataclass
class ProcessedDocument:
    """Container holding original image, processed image, and diagnostics."""

    source_path: Optional[str]
    original_image: np.ndarray
    processed_image: np.ndarray
    quality: ImageQualityMetrics
    steps_applied: List[str] = field(default_factory=list)
    config_used: Dict[str, object] = field(default_factory=dict)


def validate_image_path(image_path: str | Path) -> Path:
    """Validate that an image path exists, is a file, and uses a supported format."""
    path = Path(image_path)
    if not path.exists():
        raise ImageProcessingError(f"Image file not found: {path}")
    if not path.is_file():
        raise ImageProcessingError(f"Image path is not a file: {path}")
    if path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ImageProcessingError(
            f"Unsupported image format '{path.suffix}'. "
            f"Supported formats: {', '.join(SUPPORTED_IMAGE_EXTENSIONS)}."
        )
    if path.stat().st_size == 0:
        raise ImageProcessingError(f"Image file is empty (0 bytes): {path}")
    return path


def load_image(image_path: str | Path) -> np.ndarray:
    """Load a JPG, JPEG, or PNG image into a NumPy BGR array (Windows Unicode safe).

    Verifies file integrity with Pillow before decoding with OpenCV so
    truncated or corrupted files return explicit, actionable errors.
    """
    path = validate_image_path(image_path)

    try:
        with Image.open(path) as pil_img:
            pil_img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageProcessingError(f"Corrupted or invalid image file '{path}': {exc}") from exc

    try:
        raw_bytes = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    except Exception as exc:
        raise ImageProcessingError(f"Failed to decode image '{path}': {exc}") from exc

    if image is None or image.size == 0:
        raise ImageProcessingError(f"OpenCV could not decode image '{path}'.")

    return image


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert a BGR/BGRA image to single-channel grayscale safely."""
    if image.ndim == 2:
        return image.copy()
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def resize_image(
    image: np.ndarray,
    max_dimension: int = 2000,
    min_dimension: int = 600,
    upscale_small: bool = True,
) -> Tuple[np.ndarray, bool]:
    """Resize large or tiny images while strictly preserving aspect ratio."""
    h, w = image.shape[:2]
    longest = max(h, w)
    if longest == 0:
        raise ImageProcessingError("Cannot resize an image with zero dimensions.")

    if longest > max_dimension:
        scale = max_dimension / float(longest)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA), True

    if upscale_small and longest < min_dimension:
        # Cap upscale factor at 3x so tiny noise images do not explode in memory
        scale = min(3.0, min_dimension / float(longest))
        if scale > 1.05:
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_CUBIC), True

    return image.copy(), False


def reduce_noise(
    image: np.ndarray,
    method: str = "auto",
    blur_score: Optional[float] = None,
) -> Tuple[np.ndarray, str]:
    """Apply OpenCV noise reduction suited to the requested method or image quality."""
    chosen = method.lower().strip()
    if chosen == "none":
        return image.copy(), "none"

    if chosen == "auto":
        if blur_score is not None and blur_score < 80.0:
            # Avoid blurring already soft text; bilateral keeps edges sharp
            chosen = "bilateral"
        elif image.ndim == 2:
            chosen = "bilateral"
        else:
            chosen = "gaussian"

    if chosen == "gaussian":
        return cv2.GaussianBlur(image, (3, 3), 0), "gaussian"
    if chosen == "median":
        return cv2.medianBlur(image, 3), "median"
    if chosen == "bilateral":
        return cv2.bilateralFilter(image, d=5, sigmaColor=50, sigmaSpace=50), "bilateral"

    raise ValueError(
        f"Unsupported denoise method '{method}'. Choose from: none, gaussian, median, bilateral, auto."
    )


def adjust_brightness_contrast(
    image: np.ndarray,
    alpha: float = 1.0,
    beta: float = 0.0,
) -> np.ndarray:
    """Apply linear brightness/contrast adjustment safely."""
    return cv2.convertScaleAbs(image, alpha=alpha, beta=beta)


def enhance_contrast_clahe(
    image: np.ndarray,
    clip_limit: float = 2.0,
    tile_grid_size: Tuple[int, int] = (8, 8),
) -> np.ndarray:
    """Improve local contrast using CLAHE without blowing out page backgrounds."""
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
    if image.ndim == 2:
        return clahe.apply(image)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    l_enhanced = clahe.apply(l_ch)
    merged = cv2.merge((l_enhanced, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def apply_thresholding(image: np.ndarray, mode: str = "adaptive") -> np.ndarray:
    """Binarize an image using adaptive Gaussian or Otsu thresholding."""
    chosen = mode.lower().strip()
    if chosen == "none":
        return image.copy()

    gray = to_grayscale(image)
    if chosen == "adaptive":
        return cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=31,
            C=15,
        )
    if chosen == "otsu":
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary

    raise ValueError(
        f"Unsupported threshold mode '{mode}'. Choose from: none, adaptive, otsu."
    )


def sharpen_image(image: np.ndarray) -> np.ndarray:
    """Apply mild unsharp-mask sharpening to crisp up slightly blurred text."""
    blurred = cv2.GaussianBlur(image, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(image, 1.4, blurred, -0.4, 0)


def estimate_skew_angle(image: np.ndarray, max_angle: float = 15.0) -> float:
    """Estimate small document skew angle (degrees) using text-line Hough/minAreaRect.

    Returns ``0.0`` when the image is blank or lacks reliable horizontal lines.
    """
    gray = to_grayscale(image)
    if float(np.std(gray)) < 5.0:
        return 0.0

    # Invert binary edges so text appears white on black
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Dilate horizontally to fuse words into lines
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
    dilated = cv2.dilate(thresh, kernel, iterations=1)

    contours, _ = cv2.findContours(dilated, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    angles: List[float] = []
    min_w = max(40, int(gray.shape[1] * 0.08))

    for cnt in contours:
        rect = cv2.minAreaRect(cnt)
        (_, _), (rw, rh), _ = rect
        longest = max(rw, rh)
        shortest = max(1.0, min(rw, rh))
        if longest < min_w or (longest / shortest) < 2.2:
            continue
        # Compute angle directly from the longer box edge (OpenCV-version independent)
        pts = cv2.boxPoints(rect)
        edge1 = pts[1] - pts[0]
        edge2 = pts[2] - pts[1]
        long_edge = edge1 if np.hypot(edge1[0], edge1[1]) >= np.hypot(edge2[0], edge2[1]) else edge2
        if long_edge[0] < 0:
            long_edge = -long_edge
        angle = float(np.degrees(np.arctan2(long_edge[1], long_edge[0])))
        if -max_angle <= angle <= max_angle:
            angles.append(angle)

    if not angles:
        return 0.0
    return float(np.median(angles))


def deskew_image(
    image: np.ndarray,
    max_angle: float = 15.0,
    min_angle: float = 0.5,
) -> Tuple[np.ndarray, float]:
    """Rotate a mildly skewed document back to horizontal using median background fill."""
    angle = estimate_skew_angle(image, max_angle=max_angle)
    if abs(angle) < min_angle:
        return image.copy(), 0.0

    h, w = image.shape[:2]
    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    abs_cos = abs(rot_mat[0, 0])
    abs_sin = abs(rot_mat[0, 1])
    bound_w = int(h * abs_sin + w * abs_cos)
    bound_h = int(h * abs_cos + w * abs_sin)
    rot_mat[0, 2] += bound_w / 2.0 - center[0]
    rot_mat[1, 2] += bound_h / 2.0 - center[1]

    if image.ndim == 2:
        border_val: object = int(np.median(image))
    else:
        border_val = tuple(int(v) for v in np.median(image.reshape(-1, image.shape[2]), axis=0))

    rotated = cv2.warpAffine(
        image,
        rot_mat,
        (bound_w, bound_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_val,  # type: ignore[arg-type]
    )
    return rotated, round(angle, 2)


def assess_image_quality(image: np.ndarray) -> ImageQualityMetrics:
    """Measure resolution, blur, brightness, contrast, blankness, and skew."""
    if image is None or image.size == 0:
        raise ImageProcessingError("Cannot assess quality of an empty image array.")

    h, w = image.shape[:2]
    channels = 1 if image.ndim == 2 else int(image.shape[2])
    gray = to_grayscale(image)
    mean_b = float(np.mean(gray))
    std_c = float(np.std(gray))
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    is_blank = std_c < 4.5 or (float(np.mean(gray < 245)) < 0.002)
    is_low_res = max(h, w) < 600
    is_blurry = (not is_blank) and (blur_score < 60.0)
    skew = 0.0 if is_blank else estimate_skew_angle(gray)

    return ImageQualityMetrics(
        width=int(w),
        height=int(h),
        channels=channels,
        blur_score=blur_score,
        mean_brightness=mean_b,
        contrast_std=std_c,
        estimated_skew_angle=skew,
        is_blank=is_blank,
        is_low_resolution=is_low_res,
        is_blurry=is_blurry,
    )


def preprocess_array(
    image: np.ndarray,
    config: Optional[PreprocessConfig] = None,
    source_path: Optional[str] = None,
) -> ProcessedDocument:
    """Run configurable document preprocessing directly on an in-memory image array."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise ImageProcessingError("Input image array is empty or invalid.")

    cfg = config or PreprocessConfig()
    original = image.copy()
    quality = assess_image_quality(original)
    steps: List[str] = []

    working = original.copy()
    if quality.is_blank:
        logger.warning("Blank image detected (%s); skipping heavy enhancement.", source_path or "array")
        return ProcessedDocument(
            source_path=source_path,
            original_image=original,
            processed_image=working,
            quality=quality,
            steps_applied=["blank_image_detected_no_enhancement"],
            config_used=asdict(cfg),
        )

    # 1. Resize (preserve aspect ratio)
    working, resized = resize_image(
        working,
        max_dimension=cfg.max_dimension,
        min_dimension=cfg.min_dimension,
        upscale_small=cfg.upscale_small,
    )
    if resized:
        steps.append(f"resize({working.shape[1]}x{working.shape[0]})")

    # 2. Deskew before grayscale/thresholding if angle is meaningful
    if cfg.deskew:
        working, applied_angle = deskew_image(
            working,
            max_angle=cfg.deskew_max_angle,
            min_angle=cfg.deskew_min_angle,
        )
        if applied_angle != 0.0:
            steps.append(f"deskew({applied_angle:+.2f}deg)")

    # 3. Grayscale conversion
    if cfg.convert_grayscale and working.ndim == 3:
        working = to_grayscale(working)
        steps.append("grayscale")

    # 4. Brightness/contrast adjustment if requested or image is very dark
    if cfg.brightness_delta != 0.0 or cfg.contrast_alpha != 1.0:
        working = adjust_brightness_contrast(
            working, alpha=cfg.contrast_alpha, beta=cfg.brightness_delta
        )
        steps.append(f"brightness_contrast(alpha={cfg.contrast_alpha},beta={cfg.brightness_delta})")
    elif quality.mean_brightness < 110.0:
        boost = min(45.0, 145.0 - quality.mean_brightness)
        working = adjust_brightness_contrast(working, alpha=1.1, beta=boost)
        steps.append(f"auto_brighten(+{boost:.1f})")

    # 5. Noise reduction (quality-aware when method="auto")
    if cfg.denoise_method != "none":
        working, used_method = reduce_noise(
            working, method=cfg.denoise_method, blur_score=quality.blur_score
        )
        steps.append(f"denoise({used_method})")

    # 6. Local contrast enhancement (CLAHE) when requested or low contrast
    if cfg.enhance_contrast and quality.contrast_std < 75.0:
        working = enhance_contrast_clahe(working, clip_limit=cfg.clahe_clip_limit)
        steps.append("clahe_contrast")

    # 7. Optional sharpening for blurred images
    if cfg.sharpen or quality.is_blurry:
        working = sharpen_image(working)
        steps.append("sharpen")

    # 8. Optional thresholding (off by default to protect handwriting)
    if cfg.threshold_mode != "none":
        working = apply_thresholding(working, mode=cfg.threshold_mode)
        steps.append(f"threshold({cfg.threshold_mode})")

    return ProcessedDocument(
        source_path=source_path,
        original_image=original,
        processed_image=working,
        quality=quality,
        steps_applied=steps,
        config_used=asdict(cfg),
    )


def preprocess_document(
    image_path: str | Path,
    config: Optional[PreprocessConfig] = None,
) -> ProcessedDocument:
    """Load, validate, assess, and preprocess a document image from disk."""
    validated = validate_image_path(image_path)
    image = load_image(validated)
    return preprocess_array(image, config=config, source_path=str(validated))
