"""Standalone Phase 3 OCR & Answer Extraction Engine."""

from ocr.answer_extraction import (
    AnswerExtractionResult,
    ExtractedQuestion,
    PageTextInput,
    separate_questions_and_answers,
)
from ocr.image_processing import (
    ImageProcessingError,
    ImageQualityMetrics,
    PreprocessConfig,
    ProcessedDocument,
    preprocess_document,
)
from ocr.ocr_engine import (
    AnswerSheetOCR,
    DocumentOCRResult,
    OCRBlock,
    OCREngineError,
    PageOCRResult,
    run_ocr_pipeline,
)
from ocr.pdf_processor import (
    PDFDocumentInfo,
    PDFPageContent,
    PDFProcessingError,
    get_pdf_page_count,
    process_pdf,
    validate_pdf,
)
from ocr.text_postprocessor import PostprocessedText, clean_ocr_text

__all__ = [
    "AnswerExtractionResult",
    "AnswerSheetOCR",
    "DocumentOCRResult",
    "ExtractedQuestion",
    "ImageProcessingError",
    "ImageQualityMetrics",
    "OCRBlock",
    "OCREngineError",
    "PDFDocumentInfo",
    "PDFPageContent",
    "PDFProcessingError",
    "PageOCRResult",
    "PageTextInput",
    "PreprocessConfig",
    "ProcessedDocument",
    "PostprocessedText",
    "clean_ocr_text",
    "get_pdf_page_count",
    "preprocess_document",
    "process_pdf",
    "run_ocr_pipeline",
    "separate_questions_and_answers",
    "validate_pdf",
]
