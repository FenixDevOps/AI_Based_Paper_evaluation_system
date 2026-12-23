"""Result retrieval and teacher-only modification/approval service (normalized 10-table UUID)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.models.pg_models import (
    PgAnswerSheet,
    PgEvaluation,
    PgExamination,
    PgExtractedAnswer,
    PgFeedback,
    PgQuestion,
    PgResult,
    PgUser,
)
from backend.schemas.result import ResultResponse, ResultUpdateRequest
from backend.utils.validators import calculate_grade

VALID_APPROVAL_STATUSES = {"pending", "approved", "manual_review_required"}


def to_result_response(result: PgResult) -> ResultResponse:
    sheet = result.answer_sheet
    exam = result.examination or (sheet.examination if sheet else None)
    stu = result.student or (sheet.student if sheet else None)

    extracted_by_q: Dict[uuid.UUID, str] = {
        ea.question_id: ea.extracted_text for ea in (sheet.extracted_answers if sheet else [])
    }

    question_wise: List[Dict[str, object]] = []
    if sheet:
        evals = sorted(
            sheet.evaluations or [],
            key=lambda ev: ev.question.created_at if ev.question else ev.evaluated_at,
        )
        for ev in evals:
            q = ev.question
            ref_text = q.reference_answer.reference_answer if (q and q.reference_answer) else ""
            fb_lines = [line for line in (ev.feedback or "").splitlines() if line.strip()]
            question_wise.append(
                {
                    "question_id": str(ev.question_id),
                    "question_number": q.question_number if q else "",
                    "question_text": q.question_text if q else "",
                    "reference_answer": ref_text,
                    "student_answer": extracted_by_q.get(ev.question_id, ""),
                    "max_marks": round(float(ev.maximum_marks), 2),
                    "original_ai_marks": round(float(ev.original_ai_marks), 2),
                    "awarded_marks": round(float(ev.awarded_marks), 2),
                    "similarity_score": float(ev.similarity_score) if ev.similarity_score is not None else None,
                    "keyword_coverage": float(ev.keyword_coverage) if ev.keyword_coverage is not None else None,
                    "concept_coverage": float(ev.concept_coverage) if ev.concept_coverage is not None else None,
                    "matched_keywords": list(ev.matched_keywords or []),
                    "missing_keywords": list(ev.missing_keywords or []),
                    "rubric_evaluation": dict(ev.rubric_evaluation or {}),
                    "feedback": fb_lines,
                    "evaluation_confidence": float(ev.evaluation_confidence) if ev.evaluation_confidence is not None else None,
                    "requires_manual_review": bool(ev.requires_manual_review),
                    "evaluation_status": ev.evaluation_status,
                    "teacher_note": ev.teacher_note or "",
                }
            )

    fb_texts = [f.feedback_text for f in (result.feedback_items or [])]
    return ResultResponse(
        id=result.id,
        submission_id=result.answer_sheet_id,
        student_id=result.student_id,
        student_name=stu.full_name if stu else "",
        student_roll=stu.identifier if stu else "",
        exam_id=result.examination_id,
        exam_title=exam.title if exam else "",
        subject=exam.subject if exam else "",
        file_name=sheet.original_filename if sheet else "",
        file_size=sheet.file_size if sheet else 0,
        submitted_at=sheet.uploaded_at if sheet else result.created_at,
        ocr_status=sheet.ocr_status if sheet else "",
        ocr_confidence=float(sheet.ocr_confidence) if (sheet and sheet.ocr_confidence is not None) else None,
        evaluation_status=sheet.evaluation_status if sheet else "",
        approval_status=result.approval_status,
        question_wise_marks=question_wise,
        ai_total_marks=round(float(result.original_ai_marks), 2),
        total_marks=round(float(result.final_marks), 2),
        max_marks=round(float(result.maximum_marks), 2),
        percentage=round(float(result.percentage), 2),
        grade=result.grade,
        feedback=fb_texts,
        teacher_comment=result.teacher_comment,
        evaluation_confidence=float(result.evaluation_confidence) if result.evaluation_confidence is not None else None,
        requires_manual_review=result.requires_manual_review,
        manual_review_reasons=list(result.manual_review_reasons or []),
        modified_by_teacher_id=result.approved_by,
        approved_at=result.approved_at,
        audit_history=list(result.audit_history or []),
        created_at=result.created_at,
        updated_at=result.updated_at,
    )


def _base_result_query():
    return select(PgResult).options(
        joinedload(PgResult.student),
        joinedload(PgResult.examination),
        selectinload(PgResult.feedback_items),
        joinedload(PgResult.answer_sheet).selectinload(PgAnswerSheet.extracted_answers),
        joinedload(PgResult.answer_sheet)
        .selectinload(PgAnswerSheet.evaluations)
        .joinedload(PgEvaluation.question)
        .selectinload(PgQuestion.reference_answer),
    )


def _load_result_or_404(db: Session, result_id: uuid.UUID) -> PgResult:
    res = db.scalar(_base_result_query().where(PgResult.id == result_id))
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Result with id={result_id} not found.",
        )
    return res


def list_results_for_user(db: Session, user: PgUser) -> List[PgResult]:
    stmt = _base_result_query().order_by(PgResult.updated_at.desc())
    if user.role == "student":
        stmt = stmt.where(
            PgResult.student_id == user.id,
            PgResult.approval_status == "approved",
        )
    else:
        stmt = stmt.join(PgExamination, PgResult.examination_id == PgExamination.id).where(
            PgExamination.teacher_id == user.id
        )
    return list(db.scalars(stmt).unique().all())


def get_result_for_user(db: Session, result_id: uuid.UUID, user: PgUser) -> PgResult:
    res = _load_result_or_404(db, result_id)
    if user.role == "student":
        if res.student_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view your own evaluation results.",
            )
        if res.approval_status != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your result is awaiting teacher approval before release.",
            )
    if user.role == "teacher" and res.examination.teacher_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this result.",
        )
    return res


def update_result_by_teacher(
    db: Session,
    result_id: uuid.UUID,
    teacher: PgUser,
    payload: ResultUpdateRequest,
) -> PgResult:
    res = _load_result_or_404(db, result_id)
    if res.examination.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify results for this examination.",
        )

    changes: List[Dict[str, object]] = []
    evals_by_qid = {ev.question_id: ev for ev in (res.answer_sheet.evaluations or [])}

    if payload.question_marks is not None:
        for qm in payload.question_marks:
            ev = evals_by_qid.get(qm.question_id)
            if ev is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Question id={qm.question_id} not found in this result.",
                )
            max_m = float(ev.maximum_marks)
            new_m = float(qm.awarded_marks)
            if new_m < 0.0 or new_m > max_m:
                q_label = ev.question.question_number if ev.question else str(qm.question_id)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Awarded marks for {q_label} ({new_m}) must be between 0 and {max_m}.",
                )
            prev_m = float(ev.awarded_marks)
            # Never overwrite ev.original_ai_marks!
            ev.awarded_marks = Decimal(str(round(new_m, 2)))
            if qm.teacher_note is not None:
                ev.teacher_note = qm.teacher_note.strip()
            if abs(new_m - prev_m) > 1e-6:
                changes.append(
                    {
                        "question_id": str(qm.question_id),
                        "question_number": ev.question.question_number if ev.question else "",
                        "previous_marks": prev_m,
                        "new_marks": round(new_m, 2),
                    }
                )

    all_evals = list(res.answer_sheet.evaluations or [])
    total_marks = round(sum(float(ev.awarded_marks) for ev in all_evals), 2)
    max_marks = round(sum(float(ev.maximum_marks) for ev in all_evals), 2)
    percentage = round((total_marks / max_marks) * 100.0, 2) if max_marks > 0 else 0.0

    res.total_marks = Decimal(str(total_marks))
    res.final_marks = Decimal(str(total_marks))
    res.maximum_marks = Decimal(str(max_marks))
    res.percentage = Decimal(str(percentage))
    res.grade = calculate_grade(percentage)

    if payload.teacher_comment is not None:
        cleaned_comment = payload.teacher_comment.strip()
        res.teacher_comment = cleaned_comment
        if cleaned_comment:
            db.add(
                PgFeedback(
                    result_id=res.id,
                    question_id=None,
                    feedback_text=cleaned_comment,
                    feedback_type="teacher",
                )
            )

    if payload.approval_status is not None:
        st = payload.approval_status.strip().lower()
        if st not in VALID_APPROVAL_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid approval status '{payload.approval_status}'. Allowed: {sorted(VALID_APPROVAL_STATUSES)}.",
            )
        res.approval_status = st
        if st == "approved":
            res.requires_manual_review = False
            res.approved_at = datetime.now(timezone.utc)
            res.answer_sheet.evaluation_status = "Evaluation completed"
        elif st == "manual_review_required":
            res.requires_manual_review = True
            res.answer_sheet.evaluation_status = "Manual review required"

    res.approved_by = teacher.id
    history = list(res.audit_history or [])
    history.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "teacher_modified_result",
            "actor_id": str(teacher.id),
            "actor_name": teacher.full_name,
            "mark_changes": changes,
            "new_total_marks": total_marks,
            "approval_status": res.approval_status,
        }
    )
    res.audit_history = history

    db.commit()
    return _load_result_or_404(db, res.id)
