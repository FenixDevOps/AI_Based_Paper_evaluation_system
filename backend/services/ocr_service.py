"""OCR orchestration service using Phase 3 OCR adapter + Supabase Storage temp copy."""

from __future__ import annotations

import logging
import re
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.ocr_adapter import OCRAdapterError, extract_answer_sheet
from backend.models.pg_models import PgAnswerSheet, PgExtractedAnswer, PgQuestion
from backend.services.storage_service import StorageServiceError, local_temp_copy_for_ocr

logger = logging.getLogger(__name__)


def canonical_q_key(label: str) -> str:
    """Normalize labels like 'Q01', 'q1', '1', 'Question 1' -> 'Q1' for safe matching."""
    cleaned = str(label or "").strip().upper()
    m = re.search(r"(\d+[A-Z]?)", cleaned)
    if m:
        digits_match = re.match(r"^0*(\d+)([A-Z]?)$", m.group(1))
        if digits_match:
            return f"Q{digits_match.group(1) or '0'}{digits_match.group(2)}"
    return cleaned


def _persist_extracted_answers(
    db: Session,
    submission: PgAnswerSheet,
    exam_questions: List[PgQuestion],
    ocr_payload: Dict[str, object],
    overall_conf: float,
) -> None:
    """Upsert normalized per-question rows into extracted_answers."""
    ocr_questions = ocr_payload.get("questions", [])
    by_key: Dict[str, Dict[str, object]] = {}
    if isinstance(ocr_questions, list):
        for item in ocr_questions:
            if isinstance(item, dict):
                key = canonical_q_key(str(item.get("question_number", "")))
                if key and key not in by_key:
                    by_key[key] = item

    for q in exam_questions:
        matched = by_key.get(canonical_q_key(q.question_number))
        text_val = str(matched.get("answer_text", "")).strip() if matched else ""
        raw_page = matched.get("page_number") if matched else None
        raw_pages = matched.get("page_numbers") if matched else None
        if raw_page is None and isinstance(raw_pages, list) and raw_pages:
            raw_page = raw_pages[0]
        page_num = int(raw_page) if isinstance(raw_page, (int, float)) and int(raw_page) >= 1 else None
        has_warnings = bool(matched and (matched.get("warnings") or matched.get("is_duplicate")))
        if matched and text_val:
            status_val = "manual_review_required" if has_warnings else "extracted"
        elif matched:
            status_val = "empty"
        else:
            status_val = "missing"

        existing = db.scalar(
            select(PgExtractedAnswer).where(
                PgExtractedAnswer.answer_sheet_id == submission.id,
                PgExtractedAnswer.question_id == q.id,
            )
        )
        conf_dec = Decimal(str(round(max(0.0, min(1.0, overall_conf)), 4)))
        if existing is not None:
            existing.extracted_text = text_val
            existing.page_number = page_num
            existing.confidence_score = conf_dec
            existing.extraction_status = status_val
        else:
            db.add(
                PgExtractedAnswer(
                    answer_sheet_id=submission.id,
                    question_id=q.id,
                    extracted_text=text_val,
                    page_number=page_num,
                    confidence_score=conf_dec,
                    extraction_status=status_val,
                )
            )


def run_ocr_for_submission(
    db: Session,
    submission: PgAnswerSheet,
    exam_questions: Optional[List[PgQuestion]] = None,
    *,
    dpi: Optional[int] = None,
    force_ocr: bool = False,
) -> Dict[str, object]:
    """Run existing Phase 3 OCR on a submission (local or Supabase Storage) and persist."""
    submission.ocr_status = "Processing"
    submission.evaluation_status = "Processing"
    submission.error_message = ""
    db.commit()

    try:
        if submission.storage_path.startswith("exams/"):
            with local_temp_copy_for_ocr(submission.storage_path) as tmp_path:
                ocr_payload = extract_answer_sheet(
                    document_path=str(tmp_path),
                    dpi=dpi,
                    force_ocr=force_ocr,
                )
        else:
            ocr_payload = extract_answer_sheet(
                document_path=submission.storage_path,
                dpi=dpi,
                force_ocr=force_ocr,
            )
    except (OCRAdapterError, StorageServiceError) as exc:
        submission.ocr_status = "Failed"
        submission.evaluation_status = "Failed"
        submission.error_message = f"OCR failed: {exc}"
        db.commit()
        raise OCRAdapterError(str(exc)) from exc

    cleaned_text = str(ocr_payload.get("cleaned_text", "")).strip()
    raw_text = str(ocr_payload.get("raw_extracted_text", ""))
    confidence = max(0.0, min(1.0, float(ocr_payload.get("overall_confidence", 0.0) or 0.0)))
    needs_review = bool(ocr_payload.get("requires_manual_review", False))
    total_q = int(ocr_payload.get("total_questions", 0) or 0)

    submission.ocr_raw_text = raw_text
    submission.ocr_cleaned_text = cleaned_text
    submission.ocr_confidence = Decimal(str(round(confidence, 4)))
    submission.ocr_extracted_json = ocr_payload

    if not cleaned_text or total_q == 0 or needs_review:
        submission.ocr_status = "Manual review required"
    else:
        submission.ocr_status = "OCR completed"

    if exam_questions:
        _persist_extracted_answers(db, submission, exam_questions, ocr_payload, confidence)

    db.commit()
    db.refresh(submission)
    return ocr_payload
