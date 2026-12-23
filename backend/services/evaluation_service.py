"""End-to-end evaluation service combining Phase 3 OCR + Phase 1 AI engine
on the normalized 10-table UUID Supabase PostgreSQL schema.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from backend.adapters.ai_engine_adapter import (
    AIEngineAdapterError,
    evaluate_question_answer,
)
from backend.adapters.ocr_adapter import OCRAdapterError
from backend.models.pg_models import (
    PgEvaluation,
    PgExamination,
    PgFeedback,
    PgQuestion,
    PgResult,
    PgUser,
)
from backend.services.ocr_service import canonical_q_key, run_ocr_for_submission
from backend.services.upload_service import get_submission_or_404
from backend.utils.validators import calculate_grade

logger = logging.getLogger(__name__)


def _build_extracted_answer_map(ocr_payload: Dict[str, object]) -> Dict[str, Dict[str, object]]:
    mapping: Dict[str, Dict[str, object]] = {}
    questions = ocr_payload.get("questions", [])
    if not isinstance(questions, list):
        return mapping
    for item in questions:
        if not isinstance(item, dict):
            continue
        key = canonical_q_key(str(item.get("question_number", "")))
        if key and key not in mapping:
            mapping[key] = item
    return mapping


def _dec_opt(val: object, places: int = 4) -> Optional[Decimal]:
    if isinstance(val, (int, float)):
        return Decimal(str(round(max(0.0, min(1.0, float(val))), places)))
    return None


def evaluate_submission(
    db: Session,
    submission_id: uuid.UUID,
    requester: PgUser,
    *,
    force_ocr: bool = False,
    dpi: int = 200,
) -> PgResult:
    """Run OCR (if needed) + Phase 1 AI evaluation and persist normalized records."""
    submission = get_submission_or_404(db, submission_id)
    exam = db.scalar(
        select(PgExamination)
        .options(
            selectinload(PgExamination.questions).selectinload(PgQuestion.reference_answer),
            selectinload(PgExamination.questions).selectinload(PgQuestion.rubric),
        )
        .where(PgExamination.id == submission.examination_id)
    )
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated examination no longer exists.",
        )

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

    exam_questions: List[PgQuestion] = list(exam.questions)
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
                db, submission, exam_questions=exam_questions, dpi=dpi, force_ocr=force_ocr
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

    confidences: List[float] = []
    feedback_records: List[tuple[Optional[uuid.UUID], str, str]] = []
    any_review = bool(ocr_payload.get("requires_manual_review", False))

    total_ai_marks = 0.0
    total_max_marks = 0.0

    # Step 2: Evaluate each exam question through existing Phase 1 AI engine
    try:
        for q in exam_questions:
            ref_text = q.reference_answer.reference_answer if q.reference_answer else ""
            rubric_dict = dict(q.rubric.rubric_data or {}) if q.rubric else {}
            q_max = float(q.maximum_marks)

            matched_ocr = extracted_map.get(canonical_q_key(q.question_number))
            student_answer = (
                str(matched_ocr.get("answer_text", "")).strip()
                if matched_ocr is not None
                else ""
            )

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
                question_text=q.question_text,
                reference_answer=ref_text,
                student_answer=student_answer,
                rubric=rubric_dict,
                max_marks=q_max,
                keywords=list(q.keywords or []) or None,
                concepts=list(q.concepts or []) or None,
            )

            awarded = max(0.0, min(q_max, float(ai_res["total_marks"])))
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
            q_feedback_list = [str(m) for m in (ai_res.get("feedback", []) or [])]
            q_feedback_joined = "\n".join(q_feedback_list)
            ev_status = "manual_review_required" if q_review else "evaluated"

            existing_ev = db.scalar(
                select(PgEvaluation).where(
                    PgEvaluation.answer_sheet_id == submission.id,
                    PgEvaluation.question_id == q.id,
                )
            )
            if existing_ev is not None:
                existing_ev.original_ai_marks = Decimal(str(round(awarded, 2)))
                existing_ev.awarded_marks = Decimal(str(round(awarded, 2)))
                existing_ev.maximum_marks = Decimal(str(round(q_max, 2)))
                existing_ev.similarity_score = _dec_opt(ai_res.get("semantic_similarity"))
                existing_ev.keyword_coverage = _dec_opt(
                    kw_info.get("coverage") if isinstance(kw_info, dict) else None
                )
                existing_ev.concept_coverage = _dec_opt(
                    con_info.get("coverage") if isinstance(con_info, dict) else None
                )
                existing_ev.matched_keywords = (
                    kw_info.get("matched_keywords", []) if isinstance(kw_info, dict) else []
                )
                existing_ev.missing_keywords = (
                    kw_info.get("missing_keywords", []) if isinstance(kw_info, dict) else []
                )
                existing_ev.rubric_evaluation = ai_res.get("rubric_evaluation", {})
                existing_ev.evaluation_confidence = _dec_opt(q_conf)
                existing_ev.requires_manual_review = q_review
                existing_ev.feedback = q_feedback_joined
                existing_ev.evaluation_status = ev_status
            else:
                db.add(
                    PgEvaluation(
                        answer_sheet_id=submission.id,
                        question_id=q.id,
                        original_ai_marks=Decimal(str(round(awarded, 2))),
                        awarded_marks=Decimal(str(round(awarded, 2))),
                        maximum_marks=Decimal(str(round(q_max, 2))),
                        similarity_score=_dec_opt(ai_res.get("semantic_similarity")),
                        keyword_coverage=_dec_opt(
                            kw_info.get("coverage") if isinstance(kw_info, dict) else None
                        ),
                        concept_coverage=_dec_opt(
                            con_info.get("coverage") if isinstance(con_info, dict) else None
                        ),
                        matched_keywords=(
                            kw_info.get("matched_keywords", []) if isinstance(kw_info, dict) else []
                        ),
                        missing_keywords=(
                            kw_info.get("missing_keywords", []) if isinstance(kw_info, dict) else []
                        ),
                        rubric_evaluation=ai_res.get("rubric_evaluation", {}),
                        evaluation_confidence=_dec_opt(q_conf),
                        requires_manual_review=q_review,
                        feedback=q_feedback_joined,
                        teacher_note="",
                        evaluation_status=ev_status,
                    )
                )

            total_ai_marks += awarded
            total_max_marks += q_max
            for msg in q_feedback_list:
                feedback_records.append((q.id, f"[{q.question_number}] {msg}", "ai"))

    except AIEngineAdapterError as exc:
        db.rollback()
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
        round((total_ai_marks / total_max_marks) * 100.0, 2) if total_max_marks > 0 else 0.0
    )
    grade = calculate_grade(percentage)
    overall_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
    dedup_reasons = list(dict.fromkeys(manual_review_reasons))
    approval_status = "manual_review_required" if any_review else "pending"

    submission.evaluation_status = (
        "Manual review required" if any_review else "Evaluation completed"
    )
    submission.error_message = ""

    audit_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "ai_evaluation_completed",
        "actor_id": str(requester.id),
        "actor_role": requester.role,
        "total_marks": total_ai_marks,
        "max_marks": total_max_marks,
    }

    existing_result = db.scalar(
        select(PgResult).where(PgResult.answer_sheet_id == submission.id)
    )
    if existing_result is not None:
        history = list(existing_result.audit_history or [])
        history.append(audit_entry)
        existing_result.total_marks = Decimal(str(total_ai_marks))
        existing_result.maximum_marks = Decimal(str(total_max_marks))
        existing_result.original_ai_marks = Decimal(str(total_ai_marks))
        existing_result.final_marks = Decimal(str(total_ai_marks))
        existing_result.percentage = Decimal(str(percentage))
        existing_result.grade = grade
        existing_result.evaluation_confidence = _dec_opt(overall_conf)
        existing_result.requires_manual_review = any_review
        existing_result.manual_review_reasons = dedup_reasons
        existing_result.approval_status = approval_status
        existing_result.audit_history = history
        result_record = existing_result
        db.execute(
            delete(PgFeedback).where(
                PgFeedback.result_id == existing_result.id,
                PgFeedback.feedback_type == "ai",
            )
        )
    else:
        result_record = PgResult(
            answer_sheet_id=submission.id,
            student_id=submission.student_id,
            examination_id=submission.examination_id,
            total_marks=Decimal(str(total_ai_marks)),
            maximum_marks=Decimal(str(total_max_marks)),
            original_ai_marks=Decimal(str(total_ai_marks)),
            final_marks=Decimal(str(total_ai_marks)),
            percentage=Decimal(str(percentage)),
            grade=grade,
            evaluation_confidence=_dec_opt(overall_conf),
            requires_manual_review=any_review,
            manual_review_reasons=dedup_reasons,
            approval_status=approval_status,
            teacher_comment="",
            audit_history=[audit_entry],
        )
        db.add(result_record)
        db.flush()

    for q_id, f_text, f_type in feedback_records:
        db.add(
            PgFeedback(
                result_id=result_record.id,
                question_id=q_id,
                feedback_text=f_text,
                feedback_type=f_type,
            )
        )

    db.commit()
    db.refresh(result_record)
    return result_record
