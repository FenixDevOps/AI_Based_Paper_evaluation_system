"""OCR orchestration service using the Phase 3 OCR adapter."""

from __future__ import annotations

import logging
from typing import Dict, Optional

from sqlalchemy.orm import Session

from backend.adapters.ocr_adapter import OCRAdapterError, extract_answer_sheet
from backend.models.submission import Submission

logger = logging.getLogger(__name__)


def run_ocr_for_submission(
    db: Session,
    submission: Submission,
    *,
    dpi: Optional[int] = None,
    force_ocr: bool = False,
) -> Dict[str, object]:
    """Run existing Phase 3 OCR on a submission and persist structured output."""
    submission.ocr_status = "Processing"
    submission.evaluation_status = "Processing"
    submission.error_message = ""
    db.commit()

    try:
        ocr_payload = extract_answer_sheet(
            document_path=submission.file_path,
            dpi=dpi,
            force_ocr=force_ocr,
        )
    except OCRAdapterError as exc:
        submission.ocr_status = "Failed"
        submission.evaluation_status = "Failed"
        submission.error_message = f"OCR failed: {exc}"
        db.commit()
        raise

    cleaned_text = str(ocr_payload.get("cleaned_text", "")).strip()
    raw_text = str(ocr_payload.get("raw_extracted_text", ""))
    confidence = float(ocr_payload.get("overall_confidence", 0.0) or 0.0)
    needs_review = bool(ocr_payload.get("requires_manual_review", False))
    total_q = int(ocr_payload.get("total_questions", 0) or 0)

    submission.ocr_raw_text = raw_text
    submission.ocr_cleaned_text = cleaned_text
    submission.ocr_confidence = round(confidence, 4)
    submission.ocr_extracted_json = ocr_payload

    if not cleaned_text or total_q == 0 or needs_review:
        submission.ocr_status = "Manual review required"
    else:
        submission.ocr_status = "OCR completed"

    db.commit()
    db.refresh(submission)
    return ocr_payload
