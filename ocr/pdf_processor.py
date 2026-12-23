"""PDF validation, direct embedded-text extraction, and page rendering via PyMuPDF.

Supports both digitally generated PDFs (fast direct text extraction) and
scanned image PDFs (rendered at configurable DPI for EasyOCR), including mixed
multi-page PDFs where some pages contain digital text and others are scans.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 recommended import

    _HAS_PYMUPDF = True
except ImportError:
    try:
        import fitz  # PyMuPDF legacy import

        _HAS_PYMUPDF = True
    except ImportError:  # pragma: no cover - surfaced explicitly when called
        fitz = None  # type: ignore
        _HAS_PYMUPDF = False


class PDFProcessingError(ValueError):
    """Raised when a PDF is missing, invalid, corrupted, or password-protected."""


@dataclass
class PDFPageContent:
    """Extraction payload for a single PDF page."""

    page_number: int  # 1-indexed
    extraction_method: str  # "embedded_text", "needs_ocr", or "empty"
    text: str
    image: Optional[np.ndarray] = None
    width: int = 0
    height: int = 0
    dpi: int = 200
    char_count: int = 0
    image_count: int = 0
    has_meaningful_text: bool = False

    def to_metadata_dict(self) -> Dict[str, object]:
        return {
            "page_number": self.page_number,
            "extraction_method": self.extraction_method,
            "width": self.width,
            "height": self.height,
            "dpi": self.dpi,
            "char_count": self.char_count,
            "image_count": self.image_count,
            "has_meaningful_text": self.has_meaningful_text,
        }


@dataclass
class PDFDocumentInfo:
    """Complete page-by-page extraction bundle for a PDF document."""

    source_path: str
    page_count: int
    is_encrypted: bool
    embedded_text_pages: List[int] = field(default_factory=list)
    ocr_required_pages: List[int] = field(default_factory=list)
    empty_pages: List[int] = field(default_factory=list)
    pages: List[PDFPageContent] = field(default_factory=list)

    def to_metadata_dict(self) -> Dict[str, object]:
        return {
            "source_path": self.source_path,
            "page_count": self.page_count,
            "is_encrypted": self.is_encrypted,
            "embedded_text_pages": self.embedded_text_pages,
            "ocr_required_pages": self.ocr_required_pages,
            "empty_pages": self.empty_pages,
            "pages": [p.to_metadata_dict() for p in self.pages],
        }


def _require_pymupdf() -> None:
    if not _HAS_PYMUPDF or fitz is None:
        raise PDFProcessingError(
            "PyMuPDF (fitz) is not installed. Install with: pip install pymupdf"
        )


def validate_pdf(pdf_path: str | Path) -> Path:
    """Validate PDF file existence, extension, integrity, and encryption status."""
    _require_pymupdf()
    path = Path(pdf_path)
    if not path.exists():
        raise PDFProcessingError(f"PDF file not found: {path}")
    if not path.is_file():
        raise PDFProcessingError(f"PDF path is not a file: {path}")
    if path.suffix.lower() != ".pdf":
        raise PDFProcessingError(
            f"Unsupported document format '{path.suffix}'. Expected '.pdf'."
        )
    if path.stat().st_size == 0:
        raise PDFProcessingError(f"PDF file is empty (0 bytes): {path}")

    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        raise PDFProcessingError(f"Corrupted or invalid PDF file '{path}': {exc}") from exc

    try:
        if doc.is_encrypted:
            raise PDFProcessingError(
                f"PDF file '{path}' is password-protected/encrypted. "
                "Please provide an unlocked PDF."
            )
        if doc.page_count == 0:
            raise PDFProcessingError(f"PDF file '{path}' contains 0 pages.")
    finally:
        doc.close()

    return path


def get_pdf_page_count(pdf_path: str | Path) -> int:
    """Return total number of pages in a validated PDF document."""
    validated = validate_pdf(pdf_path)
    doc = fitz.open(str(validated))
    try:
        return int(doc.page_count)
    finally:
        doc.close()


def render_pdf_page_to_image(page: object, dpi: int = 200) -> np.ndarray:
    """Render a PyMuPDF page object to a BGR NumPy array at the requested DPI."""
    if dpi < 72 or dpi > 600:
        raise ValueError(f"Rendering DPI must be between 72 and 600, got {dpi}.")
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, alpha=False)  # type: ignore[attr-defined]
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 3:
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    if pix.n == 4:
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    return img.copy()


def _is_embedded_text_reliable(
    text: str,
    image_count: int,
    min_text_chars: int = 25,
    min_alpha_ratio: float = 0.40,
) -> bool:
    """Decide whether embedded PDF text is trustworthy or requires OCR fallback."""
    stripped = text.strip()
    if not stripped:
        return False
    # If page has embedded images and very little selectable text, treat as scanned page
    if image_count > 0 and len(stripped) < min_text_chars:
        return False
    non_space = sum(1 for ch in stripped if not ch.isspace())
    if non_space == 0:
        return False
    alnum = sum(1 for ch in stripped if ch.isalnum())
    if alnum / non_space < min_alpha_ratio:
        return False
    # Reject garbled replacement characters common in broken PDF font encodings
    if stripped.count("\ufffd") > max(2, len(stripped) * 0.05):
        return False
    return True


def process_pdf(
    pdf_path: str | Path,
    dpi: int = 200,
    min_text_chars: int = 25,
    min_alpha_ratio: float = 0.40,
    force_ocr: bool = False,
) -> PDFDocumentInfo:
    """Process a PDF page by page, preferring reliable embedded text and rendering scans.

    Args:
        pdf_path: Path to input PDF file.
        dpi: Rendering DPI for pages needing OCR (default: 200).
        min_text_chars: Minimum characters on image-containing pages to trust embedded text.
        min_alpha_ratio: Minimum alphanumeric character ratio to trust embedded text.
        force_ocr: If True, render every page to an image for OCR regardless of text layer.

    Returns:
        ``PDFDocumentInfo`` with per-page text or rendered BGR images.
    """
    validated = validate_pdf(pdf_path)
    doc = fitz.open(str(validated))
    pages: List[PDFPageContent] = []
    embedded_pages: List[int] = []
    ocr_pages: List[int] = []
    empty_pages: List[int] = []

    try:
        page_count = int(doc.page_count)
        is_encrypted = bool(doc.is_encrypted)

        for idx in range(page_count):
            page = doc.load_page(idx)
            page_num = idx + 1
            raw_text = page.get_text("text") or ""
            image_count = len(page.get_images(full=True))

            use_embedded = (not force_ocr) and _is_embedded_text_reliable(
                raw_text,
                image_count=image_count,
                min_text_chars=min_text_chars,
                min_alpha_ratio=min_alpha_ratio,
            )

            if use_embedded:
                clean_len = len(raw_text.strip())
                rect = page.rect
                pages.append(
                    PDFPageContent(
                        page_number=page_num,
                        extraction_method="embedded_text",
                        text=raw_text.strip(),
                        image=None,
                        width=int(round(rect.width)),
                        height=int(round(rect.height)),
                        dpi=dpi,
                        char_count=clean_len,
                        image_count=image_count,
                        has_meaningful_text=True,
                    )
                )
                embedded_pages.append(page_num)
            elif image_count == 0 and not raw_text.strip() and not force_ocr:
                rect = page.rect
                pages.append(
                    PDFPageContent(
                        page_number=page_num,
                        extraction_method="empty",
                        text="",
                        image=None,
                        width=int(round(rect.width)),
                        height=int(round(rect.height)),
                        dpi=dpi,
                        char_count=0,
                        image_count=0,
                        has_meaningful_text=False,
                    )
                )
                empty_pages.append(page_num)
            else:
                rendered = render_pdf_page_to_image(page, dpi=dpi)
                pages.append(
                    PDFPageContent(
                        page_number=page_num,
                        extraction_method="needs_ocr",
                        text="",
                        image=rendered,
                        width=int(rendered.shape[1]),
                        height=int(rendered.shape[0]),
                        dpi=dpi,
                        char_count=0,
                        image_count=image_count,
                        has_meaningful_text=False,
                    )
                )
                ocr_pages.append(page_num)
    finally:
        doc.close()

    return PDFDocumentInfo(
        source_path=str(validated),
        page_count=page_count,
        is_encrypted=is_encrypted,
        embedded_text_pages=embedded_pages,
        ocr_required_pages=ocr_pages,
        empty_pages=empty_pages,
        pages=pages,
    )
