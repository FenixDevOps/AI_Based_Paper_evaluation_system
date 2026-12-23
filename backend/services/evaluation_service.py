"""End-to-end evaluation service combining Phase 3 OCR and Phase 1 AI engine."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.adapters.ai_engine_adapter import (
    AIEngineAdapterError,
    evaluate_question_answer,
)
from backend.adapters.ocr_adapter import OCRAdapterError
from backend.models.exam import Examination
from backend.models.question import Question
from backend.models.result import Result
from backend.models.submission import Submission
from backend.models.user import User
from backend.services.ocr_service import run_ocr_for_submission
from backend.services.upload_service import get_submission_or_404
from backend.utils.validators import calculate_grade

logger = logging.getLogger(__name__)


def _canonical_q_key(label: str) -> str:
    """Normalize labels like 'Q01', 'q1', '1', 'Question 1' -> 'Q1' for safe matching."""
    cleaned = str(label or "").strip().upper()
    m = re.search(r"(\d+[A-Z]?)", cleaned)
    if m:
        digits_match = re.match(r"^0*(\d+)([A-Z]?)$", m.group(1))
        if digits_match:
            return f"Q{digits_match.group(1) or '0'}{digits_match.group(2)}"
    return cleaned


def _build_extracted_answer_map(ocr_payload: Dict[str, object]) -> Dict[str, Dict[str, object]]:
    """Map canonical question numbers to OCR-extracted answer entries."""
    mapping: Dict[str, Dict[str, object]] = {}
    questions = ocr_payload.get("questions", [])
    if not isinstance(questions, list):
        return mapping
    for item in questions:
        if not isinstance(item, dict):
            continue
        key = _canonical_q_key(str(item.get("question_number", "")))
        if key and key not in mapping:
            mapping[key] = item
    return mapping


def evaluate_submission(
    db: Session,
    submission_id: int,
    requester: User,
    *,
    force_ocr: bool = False,
    dpi: int = 200,
) -> Result:
    """Run OCR (if needed) + Phase 1 AI evaluation on a submission and persist Result."""
    submission = get_submission_or_404(db, submission_id)
    exam = db.scalar(
        select(Examination)
        .options(selectinload(Examination.questions))
        .where(Examination.id == submission.exam_id)
    )
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated examination no longer exists.",
        )

    # Authorization: only owning teacher or submitting student may trigger evaluation
    if requester.role == "teacher" and exam.teacher_id != requester.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to evaluate submissions for this examination.",
        )
    if requester.role == "student" and submission.student_id != requester.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only evaluate their own submissions.",
        )

    exam_questions: List[Question] = list(exam.questions)
    if not exam_questions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This examination has no configured questions to evaluate against.",
        )

    # Step 1: Run Phase 3 OCR if not already extracted or if forced
    ocr_payload: Optional[Dict[str, object]] = submission.ocr_extracted_json
    if force_ocr or not ocr_payload:
        try:
            ocr_payload = run_ocr_for_submission(
                db, submission, dpi=dpi, force_ocr=force_ocr
            )
        except OCRAdapterError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"OCR processing failed: {exc}",
            ) from exc

    submission.evaluation_status = "Processing"
    db.commit()

    extracted_map = _build_extracted_answer_map(ocr_payload)
    manual_review_reasons: List[str] = []
    if ocr_payload.get("requires_manual_review"):
        for r in ocr_payload.get("manual_review_reasons", []):  # type: ignore[union-attr]
            manual_review_reasons.append(f"OCR: {r}")

    question_wise: List[Dict[str, object]] = []
    aggregated_feedback: List[str] = []
    confidences: List[float] = []
    any_review = bool(ocr_payload.get("requires_manual_review", False))

    total_ai_marks = 0.0
    total_max_marks = 0.0

    # Step 2: Evaluate each exam question through existing Phase 1 AI engine
    try:
        for q in exam_questions:
            q_key = _canonical_q_key(q.question_number)
            matched_ocr = extracted_map.get(q_key)
            student_answer = (
                str(matched_ocr.get("answer_text", "")).strip()
                if matched_ocr is not None
                else ""
            )

            # Never invent missing answers — flag explicitly!
            if matched_ocr is None:
                manual_review_reasons.append(
                    f"{q.question_number}: No matching answer detected in OCR output."
                )
                any_review = True
            elif not student_answer:
                manual_review_reasons.append(
                    f"{q.question_number}: Extracted answer is empty."
                )
                any_review = True

            ai_res = evaluate_question_answer(
                question_text=q.description,
                reference_answer=q.reference_answer,
                student_answer=student_answer,
                rubric=q.evaluation_rubric,
                max_marks=float(q.max_marks),
                keywords=q.keywords or None,
                concepts=q.concepts or None,
            )

            awarded = float(ai_res["total_marks"])
            q_max = float(q.max_marks)
            q_review = bool(ai_res.get("requires_manual_review", False))
            if q_review:
                any_review = True
                for reason in ai_res.get("manual_review_reasons", []):  # type: ignore[union-attr]
                    manual_review_reasons.append(f"{q.question_number}: {reason}")

            q_conf = ai_res.get("evaluation_confidence")
            if isinstance(q_conf, (int, float)):
                confidences.append(float(q_conf))

            kw_info = ai_res.get("keyword_analysis", {})
            con_info = ai_res.get("concept_analysis", {})
            q_feedback = list(ai_res.get("feedback", []))  # type: ignore[arg-type]

            question_wise.append(
                {
                    "question_id": q.id,
                    "question_number": q.question_number,
                    "question_text": q.description,
                    "reference_answer": q.reference_answer,
                    "student_answer": student_answer,
                    "max_marks": round(q_max, 2),
                    "original_ai_marks": round(awarded, 2),
                    "awarded_marks": round(awarded, 2),
                    "similarity_score": ai_res.get("semantic_similarity"),
                    "keyword_coverage": kw_info.get("coverage") if isinstance(kw_info, dict) else None,
                    "concept_coverage": con_info.get("coverage") if isinstance(con_info, dict) else None,
                    "matched_keywords": kw_info.get("matched_keywords", []) if isinstance(kw_info, dict) else [],
                    "missing_keywords": kw_info.get("missing_keywords", []) if isinstance(kw_info, dict) else [],
                    "rubric_evaluation": ai_res.get("rubric_evaluation", {}),
                    "feedback": q_feedback,
                    "evaluation_confidence": q_conf,
                    "requires_manual_review": q_review,
                    "evaluation_status": (
                        "manual_review_required" if q_review else "evaluated"
                    ),
                    "teacher_note": "",
                }
            )
            total_ai_marks += awarded
            total_max_marks += q_max
            for msg in q_feedback:
                aggregated_feedback.append(f"[{q.question_number}] {msg}")

    except AIEngineAdapterError as exc:
        submission.evaluation_status = "Failed"
        submission.error_message = f"AI evaluation failed: {exc}"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI evaluation engine error: {exc}",
        ) from exc

    total_ai_marks = round(total_ai_marks, 2)
    total_max_marks = round(total_max_marks, 2)
    percentage = (
        round((total_ai_marks / total_max_marks) * 100.0, 2)
        if total_max_marks > 0
        else 0.0
    )
    grade = calculate_grade(percentage)
    overall_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
    dedup_reasons = list(dict.fromkeys(manual_review_reasons))

    approval_status = "manual_review_required" if any_review else "pending"
    submission.evaluation_status = (
        "Manual review required" if any_review else "Evaluation completed"
    )
    submission.error_message = ""

    now_iso = datetime.now(timezone.utc).isoformat()
    audit_entry = {
        "timestamp": now_iso,
        "action": "ai_evaluation_completed",
        "actor_id": requester.id,
        "actor_role": requester.role,
        "total_marks": total_ai_marks,
        "max_marks": total_max_marks,
    }

    existing_result = db.scalar(
        select(Result).where(Result.submission_id == submission.id)
    )
    if existing_result is not None:
        history = list(existing_result.audit_history or [])
        history.append(audit_entry)
        existing_result.question_wise_marks = question_wise
        existing_result.ai_total_marks = total_ai_marks
        existing_result.total_marks = total_ai_marks
        existing_result.max_marks = total_max_marks
        existing_result.percentage = percentage
        existing_result.grade = grade
        existing_result.feedback = aggregated_feedback
        existing_result.evaluation_confidence = overall_conf
        existing_result.requires_manual_review = any_review
        existing_result.manual_review_reasons = dedup_reasons
        existing_result.approval_status = approval_status
        existing_result.audit_history = history
        result_record = existing_result
    else:
        result_record = Result(
            submission_id=submission.id,
            question_wise_marks=question_wise,
            ai_total_marks=total_ai_marks,
            total_marks=total_ai_marks,
            max_marks=total_max_marks,
            percentage=percentage,
            grade=grade,
            feedback=aggregated_feedback,
            teacher_comment="",
            evaluation_confidence=overall_conf,
            requires_manual_review=any_review,
            manual_review_reasons=dedup_reasons,
            approval_status=approval_status,
            audit_history=[audit_entry],
        )
        db.add(result_record)

    db.commit()
    db.refresh(result_record)
    return result_record
