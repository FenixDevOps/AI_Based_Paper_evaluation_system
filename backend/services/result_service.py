"""Result retrieval and teacher-only modification/approval service layer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.models.exam import Examination
from backend.models.result import Result
from backend.models.submission import Submission
from backend.models.user import User
from backend.schemas.result import ResultResponse, ResultUpdateRequest
from backend.utils.validators import calculate_grade

VALID_APPROVAL_STATUSES = {"pending", "approved", "manual_review_required"}


def to_result_response(result: Result) -> ResultResponse:
    sub = result.submission
    exam = sub.examination if sub else None
    stu = sub.student if sub else None
    return ResultResponse(
        id=result.id,
        submission_id=result.submission_id,
        student_id=sub.student_id if sub else 0,
        student_name=stu.full_name if stu else "",
        student_roll=stu.identifier if stu else "",
        exam_id=sub.exam_id if sub else 0,
        exam_title=exam.title if exam else "",
        subject=exam.subject if exam else "",
        file_name=sub.original_filename if sub else "",
        file_size=sub.file_size if sub else 0,
        submitted_at=sub.submitted_at if sub else result.created_at,
        ocr_status=sub.ocr_status if sub else "",
        ocr_confidence=sub.ocr_confidence if sub else None,
        evaluation_status=sub.evaluation_status if sub else "",
        approval_status=result.approval_status,
        question_wise_marks=list(result.question_wise_marks or []),
        ai_total_marks=round(float(result.ai_total_marks), 2),
        total_marks=round(float(result.total_marks), 2),
        max_marks=round(float(result.max_marks), 2),
        percentage=round(float(result.percentage), 2),
        grade=result.grade,
        feedback=list(result.feedback or []),
        teacher_comment=result.teacher_comment,
        evaluation_confidence=result.evaluation_confidence,
        requires_manual_review=result.requires_manual_review,
        manual_review_reasons=list(result.manual_review_reasons or []),
        modified_by_teacher_id=result.modified_by_teacher_id,
        audit_history=list(result.audit_history or []),
        created_at=result.created_at,
        updated_at=result.updated_at,
    )


def _load_result_or_404(db: Session, result_id: int) -> Result:
    res = db.scalar(
        select(Result)
        .options(
            joinedload(Result.submission).joinedload(Submission.student),
            joinedload(Result.submission).joinedload(Submission.examination),
        )
        .where(Result.id == result_id)
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Result with id={result_id} not found.",
        )
    return res


def list_results_for_user(db: Session, user: User) -> List[Result]:
    stmt = (
        select(Result)
        .join(Submission, Result.submission_id == Submission.id)
        .options(
            joinedload(Result.submission).joinedload(Submission.student),
            joinedload(Result.submission).joinedload(Submission.examination),
        )
        .order_by(Result.updated_at.desc())
    )
    if user.role == "student":
        stmt = stmt.where(Submission.student_id == user.id)
    else:
        stmt = stmt.join(Examination, Submission.exam_id == Examination.id).where(
            Examination.teacher_id == user.id
        )
    return list(db.scalars(stmt).all())


def get_result_for_user(db: Session, result_id: int, user: User) -> Result:
    res = _load_result_or_404(db, result_id)
    sub = res.submission
    if user.role == "student" and sub.student_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own evaluation results.",
        )
    if user.role == "teacher" and sub.examination.teacher_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this result.",
        )
    return res


def update_result_by_teacher(
    db: Session,
    result_id: int,
    teacher: User,
    payload: ResultUpdateRequest,
) -> Result:
    res = _load_result_or_404(db, result_id)
    if res.submission.examination.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify results for this examination.",
        )

    changes: List[Dict[str, object]] = []
    updated_qw = [dict(item) for item in (res.question_wise_marks or [])]
    by_qid = {int(item["question_id"]): item for item in updated_qw if "question_id" in item}

    if payload.question_marks is not None:
        for qm in payload.question_marks:
            target = by_qid.get(int(qm.question_id))
            if target is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Question id={qm.question_id} not found in this result.",
                )
            max_m = float(target["max_marks"])
            new_m = float(qm.awarded_marks)
            if new_m < 0.0 or new_m > max_m:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Awarded marks for {target.get('question_number')} ({new_m}) "
                        f"must be between 0 and {max_m}."
                    ),
                )
            prev_m = float(target["awarded_marks"])
            # Always preserve original_ai_marks untouched!
            target.setdefault("original_ai_marks", prev_m)
            target["awarded_marks"] = round(new_m, 2)
            if qm.teacher_note is not None:
                target["teacher_note"] = qm.teacher_note.strip()
            if abs(new_m - prev_m) > 1e-6:
                changes.append(
                    {
                        "question_id": qm.question_id,
                        "question_number": target.get("question_number"),
                        "previous_marks": prev_m,
                        "new_marks": round(new_m, 2),
                    }
                )

    res.question_wise_marks = updated_qw
    total_marks = round(sum(float(item["awarded_marks"]) for item in updated_qw), 2)
    max_marks = round(sum(float(item["max_marks"]) for item in updated_qw), 2)
    percentage = round((total_marks / max_marks) * 100.0, 2) if max_marks > 0 else 0.0
    res.total_marks = total_marks
    res.max_marks = max_marks
    res.percentage = percentage
    res.grade = calculate_grade(percentage)

    if payload.teacher_comment is not None:
        res.teacher_comment = payload.teacher_comment.strip()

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
            res.submission.evaluation_status = "Evaluation completed"
        elif st == "manual_review_required":
            res.requires_manual_review = True
            res.submission.evaluation_status = "Manual review required"

    res.modified_by_teacher_id = teacher.id
    history = list(res.audit_history or [])
    history.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "teacher_modified_result",
            "actor_id": teacher.id,
            "actor_name": teacher.full_name,
            "mark_changes": changes,
            "new_total_marks": total_marks,
            "approval_status": res.approval_status,
        }
    )
    res.audit_history = history

    db.commit()
    return _load_result_or_404(db, res.id)
