"""EasyOCR-powered answer sheet OCR engine and end-to-end Phase 3 pipeline.

Features:
- Initializes the EasyOCR Reader once per (languages, gpu) configuration
- CPU-compatible (no dedicated GPU required)
- Configurable recognition languages (English ``["en"]`` by default)
- Supports JPG, JPEG, PNG images and single/multi-page PDFs (digital or scanned)
- Reading-order line reconstruction (top-to-bottom, left-to-right)
- Smart fallback to original image when preprocessing hurts recognition
- Never discards low-confidence OCR output silently; flags for manual review
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ocr.answer_extraction import (
    AnswerExtractionResult,
    PageTextInput,
    separate_questions_and_answers,
)
from ocr.image_processing import (
    ImageProcessingError,
    PreprocessConfig,
    ProcessedDocument,
    SUPPORTED_IMAGE_EXTENSIONS,
    load_image,
    preprocess_array,
    validate_image_path,
)
from ocr.pdf_processor import (
    PDFProcessingError,
    process_pdf,
    validate_pdf,
)
from ocr.text_postprocessor import clean_ocr_text

logger = logging.getLogger(__name__)

# Process-wide cache: (tuple(languages), gpu) -> easyocr.Reader
_READER_CACHE: Dict[Tuple[Tuple[str, ...], bool], object] = {}


class OCREngineError(RuntimeError):
    """Raised when EasyOCR fails to initialize or process a document."""


@dataclass
class OCRBlock:
    """Single recognized text span with bounding box and confidence."""

    text: str
    page_number: int
    confidence: float
    bbox: List[List[int]]
    low_confidence: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {
            "text": self.text,
            "page_number": self.page_number,
            "confidence": round(self.confidence, 4),
            "bbox": self.bbox,
            "low_confidence": self.low_confidence,
        }


@dataclass
class PageOCRResult:
    """OCR/extraction result for a single document page."""

    page_number: int
    extraction_method: str  # "ocr", "embedded_text", or "empty"
    raw_text: str
    cleaned_text: str
    mean_confidence: float
    min_confidence: float
    max_confidence: float
    low_confidence_blocks: int
    blocks: List[OCRBlock] = field(default_factory=list)
    used_fallback_original: bool = False
    preprocessing_steps: List[str] = field(default_factory=list)
    quality_metrics: Dict[str, object] = field(default_factory=dict)
    processing_time_seconds: float = 0.0
    status: str = "ok"
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "page_number": self.page_number,
            "extraction_method": self.extraction_method,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "mean_confidence": round(self.mean_confidence, 4),
            "min_confidence": round(self.min_confidence, 4),
            "max_confidence": round(self.max_confidence, 4),
            "low_confidence_blocks": self.low_confidence_blocks,
            "block_count": len(self.blocks),
            "blocks": [b.to_dict() for b in self.blocks],
            "used_fallback_original": self.used_fallback_original,
            "preprocessing_steps": self.preprocessing_steps,
            "quality_metrics": self.quality_metrics,
            "processing_time_seconds": round(self.processing_time_seconds, 3),
            "status": self.status,
            "warnings": self.warnings,
        }


@dataclass
class DocumentOCRResult:
    """Complete multi-page extraction payload returned by AnswerSheetOCR."""

    source_path: str
    file_type: str  # "image" or "pdf"
    page_count: int
    languages: List[str]
    raw_text: str
    cleaned_text: str
    overall_confidence: float
    pages: List[PageOCRResult] = field(default_factory=list)
    total_processing_time_seconds: float = 0.0
    status: str = "ok"
    requires_manual_review: bool = False
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "source_path": self.source_path,
            "file_type": self.file_type,
            "page_count": self.page_count,
            "languages": self.languages,
            "overall_confidence": round(self.overall_confidence, 4),
            "status": self.status,
            "requires_manual_review": self.requires_manual_review,
            "warnings": self.warnings,
            "total_processing_time_seconds": round(self.total_processing_time_seconds, 3),
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "pages": [p.to_dict() for p in self.pages],
        }


def _group_blocks_reading_order(blocks: List[OCRBlock]) -> str:
    """Reconstruct natural top-to-bottom, left-to-right lines from EasyOCR boxes."""
    if not blocks:
        return ""

    # Compute center-y, min-x, and height for each block
    items = []
    heights = []
    for b in blocks:
        ys = [pt[1] for pt in b.bbox]
        xs = [pt[0] for pt in b.bbox]
        cy = (min(ys) + max(ys)) / 2.0
        h = max(1, max(ys) - min(ys))
        heights.append(h)
        items.append((cy, min(xs), h, b))

    items.sort(key=lambda t: (t[0], t[1]))
    median_h = float(np.median(heights)) if heights else 16.0
    row_tolerance = max(8.0, median_h * 0.60)

    lines: List[List[Tuple[float, float, float, OCRBlock]]] = []
    for item in items:
        cy = item[0]
        if not lines:
            lines.append([item])
            continue
        prev_cy = float(np.mean([x[0] for x in lines[-1]]))
        if abs(cy - prev_cy) <= row_tolerance:
            lines[-1].append(item)
        else:
            lines.append([item])

    output_lines: List[str] = []
    prev_bottom: Optional[float] = None
    for row in lines:
        row.sort(key=lambda t: t[1])
        row_top = min(t[0] - t[2] / 2.0 for t in row)
        row_bottom = max(t[0] + t[2] / 2.0 for t in row)
        if prev_bottom is not None and (row_top - prev_bottom) > median_h * 1.15:
            output_lines.append("")  # preserve visible paragraph gap
        line_text = " ".join(t[3].text.strip() for t in row if t[3].text.strip())
        if line_text:
            output_lines.append(line_text)
        prev_bottom = row_bottom

    return "\n".join(output_lines).strip()


def _parse_easyocr_raw(
    raw_results: Sequence[object],
    page_number: int,
    low_conf_threshold: float,
) -> List[OCRBlock]:
    """Convert EasyOCR output tuples into typed OCRBlock entries."""
    blocks: List[OCRBlock] = []
    for item in raw_results:
        try:
            bbox_raw, text_raw, conf_raw = item  # type: ignore[misc]
        except ValueError:
            continue
        text = str(text_raw).strip()
        if not text:
            continue
        conf = float(max(0.0, min(1.0, float(conf_raw))))
        bbox = [[int(round(float(pt[0]))), int(round(float(pt[1])))] for pt in bbox_raw]
        blocks.append(
            OCRBlock(
                text=text,
                page_number=page_number,
                confidence=conf,
                bbox=bbox,
                low_confidence=(conf < low_conf_threshold),
            )
        )
    return blocks


class AnswerSheetOCR:
    """Reusable local EasyOCR engine for printed and handwritten answer sheets."""

    def __init__(
        self,
        languages: Sequence[str] = ("en",),
        gpu: bool = False,
        low_confidence_threshold: float = 0.55,
        very_low_confidence_threshold: float = 0.35,
        pdf_dpi: int = 200,
        preprocess_config: Optional[PreprocessConfig] = None,
        model_storage_directory: Optional[str] = None,
    ) -> None:
        """Configure AnswerSheetOCR (EasyOCR weights load lazily once)."""
        if not languages:
            raise ValueError("At least one OCR language code must be specified (e.g. ['en']).")
        self.languages: Tuple[str, ...] = tuple(str(lang).strip().lower() for lang in languages)
        self.gpu = bool(gpu)
        self.low_confidence_threshold = float(low_confidence_threshold)
        self.very_low_confidence_threshold = float(very_low_confidence_threshold)
        self.pdf_dpi = int(pdf_dpi)
        self.preprocess_config = preprocess_config or PreprocessConfig()
        self.model_storage_directory = model_storage_directory
        self._reader: Optional[object] = None

    @property
    def is_initialized(self) -> bool:
        return self._reader is not None

    def initialize_reader(self) -> object:
        """Initialize and cache the EasyOCR Reader once per process."""
        if self._reader is not None:
            return self._reader

        cache_key = (self.languages, self.gpu)
        if cache_key in _READER_CACHE:
            self._reader = _READER_CACHE[cache_key]
            return self._reader

        try:
            import easyocr
        except ImportError as exc:
            raise OCREngineError(
                "EasyOCR is not installed. Install with: pip install easyocr"
            ) from exc

        try:
            logger.info(
                "Initializing EasyOCR reader (languages=%s, gpu=%s)...",
                list(self.languages),
                self.gpu,
            )
            kwargs: Dict[str, object] = {"gpu": self.gpu, "verbose": False}
            if self.model_storage_directory:
                kwargs["model_storage_directory"] = self.model_storage_directory
            reader = easyocr.Reader(list(self.languages), **kwargs)
            _READER_CACHE[cache_key] = reader
            self._reader = reader
            return reader
        except Exception as exc:
            raise OCREngineError(
                f"Failed to initialize EasyOCR reader for languages {list(self.languages)}: {exc}"
            ) from exc

    def _run_reader_on_array(self, image: np.ndarray, page_number: int) -> List[OCRBlock]:
        reader = self.initialize_reader()
        try:
            raw_results = reader.readtext(image, detail=1, paragraph=False)  # type: ignore[attr-defined]
        except Exception as exc:
            raise OCREngineError(f"EasyOCR failed on page {page_number}: {exc}") from exc
        return _parse_easyocr_raw(raw_results, page_number, self.low_confidence_threshold)

    def _ocr_image_array(
        self,
        image: np.ndarray,
        page_number: int,
        use_preprocessing: bool = True,
        fallback_to_original: bool = True,
        source_label: str = "array",
    ) -> PageOCRResult:
        t0 = time.perf_counter()
        warnings: List[str] = []
        steps: List[str] = []
        quality_dict: Dict[str, object] = {}
        used_fallback = False

        if use_preprocessing:
            proc: ProcessedDocument = preprocess_array(
                image, config=self.preprocess_config, source_path=source_label
            )
            steps = proc.steps_applied
            quality_dict = proc.quality.to_dict()
            if proc.quality.is_blank:
                warnings.append(f"Page {page_number} appears blank; no OCR text expected.")
                elapsed = time.perf_counter() - t0
                return PageOCRResult(
                    page_number=page_number,
                    extraction_method="ocr",
                    raw_text="",
                    cleaned_text="",
                    mean_confidence=0.0,
                    min_confidence=0.0,
                    max_confidence=0.0,
                    low_confidence_blocks=0,
                    blocks=[],
                    preprocessing_steps=steps,
                    quality_metrics=quality_dict,
                    processing_time_seconds=elapsed,
                    status="blank",
                    warnings=warnings,
                )
            if proc.quality.is_blurry:
                warnings.append(
                    f"Page {page_number} appears blurry (blur_score={proc.quality.blur_score:.1f})."
                )
            if proc.quality.is_low_resolution:
                warnings.append(
                    f"Page {page_number} has low resolution ({proc.quality.width}x{proc.quality.height})."
                )
            candidate_img = proc.processed_image
            original_img = proc.original_image
        else:
            candidate_img = image
            original_img = image

        blocks = self._run_reader_on_array(candidate_img, page_number=page_number)
        mean_conf = float(np.mean([b.confidence for b in blocks])) if blocks else 0.0

        # Fallback to retained original image if preprocessing yielded empty or very weak OCR
        if (
            use_preprocessing
            and fallback_to_original
            and (not blocks or mean_conf < 0.45)
        ):
            orig_blocks = self._run_reader_on_array(original_img, page_number=page_number)
            orig_conf = float(np.mean([b.confidence for b in orig_blocks])) if orig_blocks else 0.0
            # Prefer original if it recovered text or beat processed confidence meaningfully
            if (orig_blocks and not blocks) or (orig_conf > mean_conf + 0.05):
                blocks = orig_blocks
                mean_conf = orig_conf
                used_fallback = True
                warnings.append(
                    f"Page {page_number}: fell back to original image for better OCR confidence ({orig_conf:.2f})."
                )

        raw_text = _group_blocks_reading_order(blocks)
        cleaned = clean_ocr_text(raw_text).cleaned_text
        confs = [b.confidence for b in blocks]
        min_conf = float(min(confs)) if confs else 0.0
        max_conf = float(max(confs)) if confs else 0.0
        low_count = sum(1 for b in blocks if b.low_confidence)

        if not blocks:
            warnings.append(f"Page {page_number}: OCR detected no readable text.")
            status = "no_text"
        elif mean_conf < self.very_low_confidence_threshold:
            warnings.append(
                f"Page {page_number}: very low OCR confidence ({mean_conf:.2f}); manual verification required."
            )
            status = "low_confidence"
        elif mean_conf < self.low_confidence_threshold or low_count > 0:
            warnings.append(
                f"Page {page_number}: {low_count} low-confidence block(s) detected (mean={mean_conf:.2f}); verify text."
            )
            status = "ok_with_warnings"
        else:
            status = "ok"

        return PageOCRResult(
            page_number=page_number,
            extraction_method="ocr",
            raw_text=raw_text,
            cleaned_text=cleaned,
            mean_confidence=mean_conf,
            min_confidence=min_conf,
            max_confidence=max_conf,
            low_confidence_blocks=low_count,
            blocks=blocks,
            used_fallback_original=used_fallback,
            preprocessing_steps=steps,
            quality_metrics=quality_dict,
            processing_time_seconds=time.perf_counter() - t0,
            status=status,
            warnings=warnings,
        )

    def extract_text_from_image(
        self,
        image_path: str | Path,
        use_preprocessing: bool = True,
        fallback_to_original: bool = True,
    ) -> DocumentOCRResult:
        """Validate, preprocess, and extract text from a JPG, JPEG, or PNG image."""
        t0 = time.perf_counter()
        validated = validate_image_path(image_path)
        image = load_image(validated)
        page_res = self._ocr_image_array(
            image,
            page_number=1,
            use_preprocessing=use_preprocessing,
            fallback_to_original=fallback_to_original,
            source_label=str(validated),
        )
        review_needed = page_res.status != "ok"
        return DocumentOCRResult(
            source_path=str(validated),
            file_type="image",
            page_count=1,
            languages=list(self.languages),
            raw_text=page_res.raw_text,
            cleaned_text=page_res.cleaned_text,
            overall_confidence=page_res.mean_confidence,
            pages=[page_res],
            total_processing_time_seconds=time.perf_counter() - t0,
            status=page_res.status,
            requires_manual_review=review_needed,
            warnings=list(page_res.warnings),
        )

    def extract_text_from_pdf(
        self,
        pdf_path: str | Path,
        dpi: Optional[int] = None,
        force_ocr: bool = False,
        use_preprocessing: bool = True,
        fallback_to_original: bool = True,
    ) -> DocumentOCRResult:
        """Extract text page by page from digital, scanned, or mixed multi-page PDFs."""
        t0 = time.perf_counter()
        validated = validate_pdf(pdf_path)
        render_dpi = dpi or self.pdf_dpi
        pdf_info = process_pdf(validated, dpi=render_dpi, force_ocr=force_ocr)

        page_results: List[PageOCRResult] = []
        all_warnings: List[str] = []

        for p in pdf_info.pages:
            if p.extraction_method == "embedded_text":
                pt0 = time.perf_counter()
                cleaned = clean_ocr_text(p.text).cleaned_text
                pr = PageOCRResult(
                    page_number=p.page_number,
                    extraction_method="embedded_text",
                    raw_text=p.text,
                    cleaned_text=cleaned,
                    mean_confidence=1.0,
                    min_confidence=1.0,
                    max_confidence=1.0,
                    low_confidence_blocks=0,
                    blocks=[],
                    quality_metrics={"width": p.width, "height": p.height, "image_count": p.image_count},
                    processing_time_seconds=time.perf_counter() - pt0,
                    status="ok",
                    warnings=[],
                )
            elif p.extraction_method == "empty":
                pr = PageOCRResult(
                    page_number=p.page_number,
                    extraction_method="empty",
                    raw_text="",
                    cleaned_text="",
                    mean_confidence=0.0,
                    min_confidence=0.0,
                    max_confidence=0.0,
                    low_confidence_blocks=0,
                    blocks=[],
                    quality_metrics={"width": p.width, "height": p.height},
                    processing_time_seconds=0.0,
                    status="blank",
                    warnings=[f"Page {p.page_number} is empty."],
                )
            else:
                assert p.image is not None
                pr = self._ocr_image_array(
                    p.image,
                    page_number=p.page_number,
                    use_preprocessing=use_preprocessing,
                    fallback_to_original=fallback_to_original,
                    source_label=f"{validated}#page={p.page_number}",
                )

            page_results.append(pr)
            all_warnings.extend(pr.warnings)

        raw_combined = "\n\n".join(pr.raw_text for pr in page_results if pr.raw_text.strip())
        clean_combined = "\n\n".join(pr.cleaned_text for pr in page_results if pr.cleaned_text.strip())

        non_empty_confs = [pr.mean_confidence for pr in page_results if pr.raw_text.strip()]
        overall_conf = float(np.mean(non_empty_confs)) if non_empty_confs else 0.0
        review_needed = any(pr.status != "ok" for pr in page_results) or not clean_combined
        overall_status = (
            "no_text" if not clean_combined else ("ok_with_warnings" if review_needed else "ok")
        )

        return DocumentOCRResult(
            source_path=str(validated),
            file_type="pdf",
            page_count=pdf_info.page_count,
            languages=list(self.languages),
            raw_text=raw_combined,
            cleaned_text=clean_combined,
            overall_confidence=overall_conf,
            pages=page_results,
            total_processing_time_seconds=time.perf_counter() - t0,
            status=overall_status,
            requires_manual_review=review_needed,
            warnings=all_warnings,
        )

    def extract_text(
        self,
        document_path: str | Path,
        *,
        use_preprocessing: bool = True,
        fallback_to_original: bool = True,
        dpi: Optional[int] = None,
        force_ocr: bool = False,
    ) -> DocumentOCRResult:
        """Dispatch extraction automatically for JPG, JPEG, PNG, or PDF inputs."""
        path = Path(document_path)
        ext = path.suffix.lower()
        if ext in SUPPORTED_IMAGE_EXTENSIONS:
            return self.extract_text_from_image(
                path,
                use_preprocessing=use_preprocessing,
                fallback_to_original=fallback_to_original,
            )
        if ext == ".pdf":
            return self.extract_text_from_pdf(
                path,
                dpi=dpi,
                force_ocr=force_ocr,
                use_preprocessing=use_preprocessing,
                fallback_to_original=fallback_to_original,
            )
        raise ValueError(
            f"Unsupported document type '{ext}'. Supported: "
            f"{', '.join(SUPPORTED_IMAGE_EXTENSIONS)}, .pdf"
        )

    def get_confidence_scores(self, result: DocumentOCRResult) -> Dict[str, object]:
        """Return aggregated OCR confidence statistics for a processed document."""
        all_blocks = [b for p in result.pages for b in p.blocks]
        page_scores = [
            {
                "page_number": p.page_number,
                "extraction_method": p.extraction_method,
                "mean_confidence": round(p.mean_confidence, 4),
                "min_confidence": round(p.min_confidence, 4),
                "max_confidence": round(p.max_confidence, 4),
                "low_confidence_blocks": p.low_confidence_blocks,
            }
            for p in result.pages
        ]
        flagged = [b.to_dict() for b in all_blocks if b.low_confidence]
        return {
            "overall_confidence": round(result.overall_confidence, 4),
            "low_confidence_threshold": self.low_confidence_threshold,
            "total_ocr_blocks": len(all_blocks),
            "low_confidence_block_count": len(flagged),
            "page_scores": page_scores,
            "flagged_blocks": flagged,
        }


def run_ocr_pipeline(
    document_path: str | Path,
    ocr_engine: Optional[AnswerSheetOCR] = None,
    *,
    languages: Sequence[str] = ("en",),
    use_preprocessing: bool = True,
    fallback_to_original: bool = True,
    dpi: int = 200,
    force_ocr: bool = False,
) -> Dict[str, object]:
    """Run the complete standalone Phase 3 OCR pipeline returning structured JSON data.

    Pipeline:
        Validation -> PDF/Image Handling -> Preprocessing -> EasyOCR ->
        Text Postprocessing -> Question Detection -> Answer Separation -> JSON dict
    """
    engine = ocr_engine or AnswerSheetOCR(languages=languages, pdf_dpi=dpi)
    doc_result = engine.extract_text(
        document_path,
        use_preprocessing=use_preprocessing,
        fallback_to_original=fallback_to_original,
        dpi=dpi,
        force_ocr=force_ocr,
    )
    confidence_summary = engine.get_confidence_scores(doc_result)

    page_inputs = [
        PageTextInput(page_number=p.page_number, text=p.cleaned_text)
        for p in doc_result.pages
    ]
    qa_result: AnswerExtractionResult = separate_questions_and_answers(
        page_inputs, raw_extracted_text=doc_result.raw_text
    )

    combined_review_reasons = list(
        dict.fromkeys(list(doc_result.warnings) + list(qa_result.review_reasons))
    )
    requires_review = bool(doc_result.requires_manual_review or qa_result.requires_manual_review)

    return {
        "source_path": doc_result.source_path,
        "file_type": doc_result.file_type,
        "page_count": doc_result.page_count,
        "languages": doc_result.languages,
        "status": doc_result.status,
        "overall_confidence": round(doc_result.overall_confidence, 4),
        "confidence_summary": confidence_summary,
        "total_processing_time_seconds": round(doc_result.total_processing_time_seconds, 3),
        "total_questions": qa_result.total_questions,
        "questions": [q.to_dict() for q in qa_result.questions],
        "unassigned_text": qa_result.unassigned_text,
        "ambiguous_structure": qa_result.ambiguous_structure,
        "requires_manual_review": requires_review,
        "manual_review_reasons": combined_review_reasons,
        "raw_extracted_text": doc_result.raw_text,
        "cleaned_text": doc_result.cleaned_text,
        "pages": [p.to_dict() for p in doc_result.pages],
    }
