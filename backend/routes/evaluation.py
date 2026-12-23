"""OCR extraction and end-to-end AI Evaluation trigger routes (UUID-ready)."""

from __future__ import annotations

import uuid
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.adapters.ocr_adapter import OCRAdapterError
from backend.database import get_db
from backend.models.pg_models import PgExamination, PgExtractedAnswer, PgQuestion, PgUser
from backend.schemas.result import EvaluateRequest, ResultResponse
from backend.services.evaluation_service import evaluate_submission
from backend.services.ocr_service import run_ocr_for_submission
from backend.services.result_service import get_result_for_user, to_result_response
from backend.services.upload_service import get_submission_or_404
from backend.utils.security import require_teacher

router = APIRouter(tags=["Evaluation"])


@router.post("/ocr/{submission_id}")
def trigger_ocr_only(
    submission_id: uuid.UUID,
    force_ocr: bool = Query(default=False),
    dpi: int = Query(default=200, ge=72, le=600),
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Dict[str, object]:
    """Run existing Phase 3 OCR on an uploaded submission and store extracted_answers."""
    submission = get_submission_or_404(db, submission_id)
    exam = db.scalar(
        select(PgExamination)
        .options(selectinload(PgExamination.questions))
        .where(PgExamination.id == submission.examination_id)
    )
    if exam is None or exam.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to run OCR on this submission.",
        )

    try:
        ocr_payload = run_ocr_for_submission(
            db,
            submission,
            exam_questions=list(exam.questions),
            dpi=dpi,
            force_ocr=force_ocr,
        )
    except OCRAdapterError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"OCR processing failed: {exc}",
        ) from exc

    extracted_rows = list(
        db.scalars(
            select(PgExtractedAnswer).where(PgExtractedAnswer.answer_sheet_id == submission.id)
        ).all()
    )
    q_label_by_id = {q.id: q.question_number for q in exam.questions}
    return {
        "submission_id": str(submission.id),
        "ocr_status": submission.ocr_status,
        "ocr_confidence": float(submission.ocr_confidence) if submission.ocr_confidence is not None else None,
        "page_count": ocr_payload.get("page_count", 0),
        "total_questions_detected": ocr_payload.get("total_questions", 0),
        "requires_manual_review": bool(ocr_payload.get("requires_manual_review", False)),
        "manual_review_reasons": list(ocr_payload.get("manual_review_reasons", []) or []),
        "cleaned_text": submission.ocr_cleaned_text,
        "extracted_answers": [
            {
                "question_id": str(ea.question_id),
                "question_number": q_label_by_id.get(ea.question_id, ""),
                "extracted_text": ea.extracted_text,
                "page_number": ea.page_number,
                "confidence_score": float(ea.confidence_score) if ea.confidence_score is not None else None,
                "extraction_status": ea.extraction_status,
            }
            for ea in extracted_rows
        ],
    }


@router.post("/evaluate", response_model=ResultResponse)
def trigger_evaluation(
    payload: EvaluateRequest,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ResultResponse:
    """Run existing Phase 3 OCR (if needed) + Phase 1 AI Evaluation on a submission."""
    result = evaluate_submission(
        db=db,
        submission_id=payload.submission_id,
        requester=teacher,
        force_ocr=payload.force_ocr,
        dpi=payload.dpi,
    )
    loaded = get_result_for_user(db, result.id, teacher)
    return to_result_response(loaded)
