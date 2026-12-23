"""Examination management service layer (Supabase PostgreSQL 10-table UUID)."""

from __future__ import annotations

import uuid
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.models.pg_models import PgExamination, PgQuestion, PgUser
from backend.schemas.exam import ExamCreateRequest, ExamResponse, ExamUpdateRequest
from backend.schemas.question import QuestionResponse
from backend.utils.validators import VALID_EXAM_STATUSES

ALL_EXAM_STATUSES = VALID_EXAM_STATUSES | {"draft", "archived"}


def _validate_status(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in ALL_EXAM_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid exam status '{value}'. Allowed: {sorted(ALL_EXAM_STATUSES)}.",
        )
    return cleaned


def to_question_response(q: PgQuestion, *, include_solution: bool = True) -> QuestionResponse:
    ref_text = q.reference_answer.reference_answer if (include_solution and q.reference_answer) else ""
    rubric_dict = (
        {k: float(v) for k, v in (q.rubric.rubric_data or {}).items()}
        if (include_solution and q.rubric)
        else {}
    )
    return QuestionResponse(
        id=q.id,
        exam_id=q.examination_id,
        question_number=q.question_number,
        description=q.question_text,
        max_marks=float(q.maximum_marks),
        reference_answer=ref_text,
        evaluation_rubric=rubric_dict,
        keywords=list(q.keywords or []) if include_solution else [],
        concepts=list(q.concepts or []) if include_solution else [],
        created_at=q.created_at,
    )


def to_exam_response(exam: PgExamination, *, include_solutions: bool = True) -> ExamResponse:
    return ExamResponse(
        id=exam.id,
        teacher_id=exam.teacher_id,
        code=exam.code,
        title=exam.title,
        subject=exam.subject,
        semester=exam.semester,
        description=exam.description,
        exam_date=exam.examination_date,
        due_date=exam.due_date or exam.examination_date,
        duration_minutes=exam.duration,
        total_marks=float(exam.total_marks),
        number_of_questions=exam.number_of_questions,
        enrolled_students=exam.enrolled_students,
        status=exam.status,
        created_at=exam.created_at,
        updated_at=exam.updated_at,
        questions=[
            to_question_response(q, include_solution=include_solutions)
            for q in (exam.questions or [])
        ],
    )


def create_exam(db: Session, teacher: PgUser, payload: ExamCreateRequest) -> PgExamination:
    status_val = _validate_status(payload.status)
    exam = PgExamination(
        teacher_id=teacher.id,
        code=payload.code.strip().upper(),
        title=payload.title.strip(),
        subject=payload.subject.strip(),
        semester=payload.semester.strip(),
        description=payload.description.strip(),
        examination_date=payload.exam_date.strip(),
        due_date=(payload.due_date or payload.exam_date).strip(),
        duration=payload.duration_minutes,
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
    user: PgUser,
    *,
    status_filter: Optional[str] = None,
    subject_filter: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[int, List[PgExamination]]:
    stmt = select(PgExamination).options(
        selectinload(PgExamination.questions).selectinload(PgQuestion.reference_answer),
        selectinload(PgExamination.questions).selectinload(PgQuestion.rubric),
    )
    count_stmt = select(func.count(PgExamination.id))

    if user.role == "teacher":
        stmt = stmt.where(PgExamination.teacher_id == user.id)
        count_stmt = count_stmt.where(PgExamination.teacher_id == user.id)
    else:
        stmt = stmt.where(PgExamination.status.in_(("upcoming", "active", "completed")))
        count_stmt = count_stmt.where(PgExamination.status.in_(("upcoming", "active", "completed")))

    if status_filter:
        st = _validate_status(status_filter)
        stmt = stmt.where(PgExamination.status == st)
        count_stmt = count_stmt.where(PgExamination.status == st)

    if subject_filter:
        sf = subject_filter.strip()
        stmt = stmt.where(func.lower(PgExamination.subject) == sf.lower())
        count_stmt = count_stmt.where(func.lower(PgExamination.subject) == sf.lower())

    if search:
        pattern = f"%{search.strip().lower()}%"
        cond = (
            func.lower(PgExamination.title).like(pattern)
            | func.lower(PgExamination.code).like(pattern)
            | func.lower(PgExamination.subject).like(pattern)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    items = list(
        db.scalars(
            stmt.order_by(PgExamination.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )
    return total, items


def get_exam_or_404(db: Session, exam_id: uuid.UUID) -> PgExamination:
    exam = db.scalar(
        select(PgExamination)
        .options(
            selectinload(PgExamination.questions).selectinload(PgQuestion.reference_answer),
            selectinload(PgExamination.questions).selectinload(PgQuestion.rubric),
        )
        .where(PgExamination.id == exam_id)
    )
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Examination with id={exam_id} not found.",
        )
    return exam


def assert_exam_owner(exam: PgExamination, teacher: PgUser) -> None:
    if exam.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this examination.",
        )


def update_exam(
    db: Session,
    exam_id: uuid.UUID,
    teacher: PgUser,
    payload: ExamUpdateRequest,
) -> PgExamination:
    exam = get_exam_or_404(db, exam_id)
    assert_exam_owner(exam, teacher)

    field_map = {
        "exam_date": "examination_date",
        "duration_minutes": "duration",
    }
    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        updates["status"] = _validate_status(updates["status"])
    if "code" in updates and updates["code"] is not None:
        updates["code"] = updates["code"].strip().upper()
    for key, val in updates.items():
        if val is not None:
            attr = field_map.get(key, key)
            setattr(exam, attr, val.strip() if isinstance(val, str) else val)

    db.commit()
    return get_exam_or_404(db, exam.id)


def delete_exam(db: Session, exam_id: uuid.UUID, teacher: PgUser) -> None:
    exam = get_exam_or_404(db, exam_id)
    assert_exam_owner(exam, teacher)
    try:
        db.delete(exam)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot delete this examination because it has dependent questions, "
                "submissions, or results. Archive it instead to preserve history."
            ),
        ) from exc


def recalculate_exam_totals(db: Session, exam: PgExamination) -> None:
    """Keep exam total_marks and number_of_questions synchronized with its questions."""
    db.flush()
    db.refresh(exam, attribute_names=["questions"])
    exam.number_of_questions = len(exam.questions)
    exam.total_marks = round(sum(float(q.maximum_marks) for q in exam.questions), 2)
    db.commit()
