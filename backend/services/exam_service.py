"""Examination management service layer."""

from __future__ import annotations

from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.models.exam import Examination
from backend.models.user import User
from backend.schemas.exam import ExamCreateRequest, ExamUpdateRequest
from backend.utils.validators import VALID_EXAM_STATUSES


def _validate_status(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in VALID_EXAM_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid exam status '{value}'. Allowed: {sorted(VALID_EXAM_STATUSES)}.",
        )
    return cleaned


def create_exam(db: Session, teacher: User, payload: ExamCreateRequest) -> Examination:
    status_val = _validate_status(payload.status)
    exam = Examination(
        teacher_id=teacher.id,
        code=payload.code.strip().upper(),
        title=payload.title.strip(),
        subject=payload.subject.strip(),
        semester=payload.semester.strip(),
        description=payload.description.strip(),
        exam_date=payload.exam_date.strip(),
        due_date=(payload.due_date or payload.exam_date).strip(),
        duration_minutes=payload.duration_minutes,
        total_marks=round(float(payload.total_marks), 2),
        number_of_questions=payload.number_of_questions,
        enrolled_students=payload.enrolled_students,
        status=status_val,
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


def list_exams(
    db: Session,
    user: User,
    *,
    status_filter: Optional[str] = None,
    subject_filter: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[int, List[Examination]]:
    stmt = select(Examination).options(selectinload(Examination.questions))
    count_stmt = select(func.count(Examination.id))

    # Teachers see their own exams; students see all published exams
    if user.role == "teacher":
        stmt = stmt.where(Examination.teacher_id == user.id)
        count_stmt = count_stmt.where(Examination.teacher_id == user.id)

    if status_filter:
        st = _validate_status(status_filter)
        stmt = stmt.where(Examination.status == st)
        count_stmt = count_stmt.where(Examination.status == st)

    if subject_filter:
        sf = subject_filter.strip()
        stmt = stmt.where(func.lower(Examination.subject) == sf.lower())
        count_stmt = count_stmt.where(func.lower(Examination.subject) == sf.lower())

    if search:
        pattern = f"%{search.strip().lower()}%"
        cond = (
            func.lower(Examination.title).like(pattern)
            | func.lower(Examination.code).like(pattern)
            | func.lower(Examination.subject).like(pattern)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    items = list(
        db.scalars(
            stmt.order_by(Examination.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )
    return total, items


def get_exam_or_404(db: Session, exam_id: int) -> Examination:
    exam = db.scalar(
        select(Examination)
        .options(selectinload(Examination.questions))
        .where(Examination.id == exam_id)
    )
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Examination with id={exam_id} not found.",
        )
    return exam


def assert_exam_owner(exam: Examination, teacher: User) -> None:
    if exam.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this examination.",
        )


def update_exam(
    db: Session,
    exam_id: int,
    teacher: User,
    payload: ExamUpdateRequest,
) -> Examination:
    exam = get_exam_or_404(db, exam_id)
    assert_exam_owner(exam, teacher)

    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        updates["status"] = _validate_status(updates["status"])
    if "code" in updates and updates["code"] is not None:
        updates["code"] = updates["code"].strip().upper()
    for key, val in updates.items():
        if val is not None:
            setattr(exam, key, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(exam)
    return get_exam_or_404(db, exam.id)


def delete_exam(db: Session, exam_id: int, teacher: User) -> None:
    exam = get_exam_or_404(db, exam_id)
    assert_exam_owner(exam, teacher)
    db.delete(exam)
    db.commit()


def recalculate_exam_totals(db: Session, exam: Examination) -> None:
    """Keep exam total_marks and number_of_questions synchronized with its questions."""
    db.flush()
    db.refresh(exam, attribute_names=["questions"])
    exam.number_of_questions = len(exam.questions)
    exam.total_marks = round(sum(float(q.max_marks) for q in exam.questions), 2)
    db.commit()
