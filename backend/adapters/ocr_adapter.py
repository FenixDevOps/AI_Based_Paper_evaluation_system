"""Adapter wrapping the existing Phase 3 OCR system without modifying it.

Reuses ``ocr.ocr_engine.AnswerSheetOCR`` and ``ocr.ocr_engine.run_ocr_pipeline``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional, Sequence

from backend.config import get_settings
from ocr.image_processing import ImageProcessingError
from ocr.ocr_engine import AnswerSheetOCR, OCREngineError, run_ocr_pipeline
from ocr.pdf_processor import PDFProcessingError

logger = logging.getLogger(__name__)

_SHARED_OCR_ENGINE: Optional[AnswerSheetOCR] = None


class OCRAdapterError(RuntimeError):
    """Raised when the underlying Phase 3 OCR engine fails to process a document."""


def get_shared_ocr_engine(
    languages: Optional[Sequence[str]] = None,
    dpi: Optional[int] = None,
) -> AnswerSheetOCR:
    """Return a cached singleton instance of Phase 3 AnswerSheetOCR."""
    global _SHARED_OCR_ENGINE
    settings = get_settings()
    active_langs = tuple(languages or settings.ocr_language_list)
    active_dpi = int(dpi or settings.ocr_pdf_dpi)

    if (
        _SHARED_OCR_ENGINE is None
        or _SHARED_OCR_ENGINE.languages != active_langs
    ):
        logger.info("Creating shared Phase 3 AnswerSheetOCR instance (langs=%s)", active_langs)
        _SHARED_OCR_ENGINE = AnswerSheetOCR(
            languages=active_langs,
            gpu=False,
            pdf_dpi=active_dpi,
        )
    return _SHARED_OCR_ENGINE


def extract_answer_sheet(
    document_path: str | Path,
    *,
    dpi: Optional[int] = None,
    force_ocr: bool = False,
) -> Dict[str, object]:
    """Invoke Phase 3 ``run_ocr_pipeline`` on an uploaded image or PDF file."""
    path = Path(document_path)
    if not path.exists():
        raise OCRAdapterError(f"Uploaded file not found on disk: {path.name}")

    settings = get_settings()
    render_dpi = int(dpi or settings.ocr_pdf_dpi)
    engine = get_shared_ocr_engine(dpi=render_dpi)

    try:
        return run_ocr_pipeline(
            document_path=path,
            ocr_engine=engine,
            dpi=render_dpi,
            force_ocr=force_ocr,
        )
    except (ImageProcessingError, PDFProcessingError, OCREngineError, ValueError) as exc:
        logger.error("Phase 3 OCR adapter failure on %s: %s", path.name, exc)
        raise OCRAdapterError(str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected OCR failure on %s", path.name)
        raise OCRAdapterError(f"Unexpected OCR processing error: {exc}") from exc
