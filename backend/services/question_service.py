"""Question management service layer (normalized questions + reference_answers + rubrics)."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal
from typing import List

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.models.pg_models import PgQuestion, PgReferenceAnswer, PgRubric, PgUser
from backend.schemas.question import QuestionCreateRequest, QuestionUpdateRequest
from backend.services.exam_service import (
    assert_exam_owner,
    get_exam_or_404,
    recalculate_exam_totals,
)
from backend.utils.validators import normalize_rubric_to_dict


def _normalize_q_number(raw: str) -> str:
    cleaned = re.sub(r"\s+", "", raw.strip()).upper()
    if re.match(r"^\d+[A-Z]?$", cleaned):
        return f"Q{cleaned}"
    return cleaned


def create_question(
    db: Session,
    teacher: PgUser,
    payload: QuestionCreateRequest,
) -> PgQuestion:
    exam = get_exam_or_404(db, payload.exam_id)
    assert_exam_owner(exam, teacher)

    q_num = _normalize_q_number(payload.question_number)
    duplicate = db.scalar(
        select(PgQuestion).where(
            PgQuestion.examination_id == exam.id,
            func.upper(PgQuestion.question_number) == q_num.upper(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Question number '{q_num}' already exists in examination {exam.id}.",
        )

    try:
        rubric_dict = normalize_rubric_to_dict(payload.evaluation_rubric, float(payload.max_marks))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    max_m = Decimal(str(round(float(payload.max_marks), 2)))
    question = PgQuestion(
        examination_id=exam.id,
        question_number=q_num,
        question_text=payload.description.strip(),
        maximum_marks=max_m,
        keywords=[k.strip() for k in payload.keywords if str(k).strip()],
        concepts=payload.concepts or [],
        reference_answer=PgReferenceAnswer(reference_answer=payload.reference_answer.strip()),
        rubric=PgRubric(rubric_data=rubric_dict, maximum_marks=max_m),
    )
    db.add(question)
    db.flush()
    recalculate_exam_totals(db, exam)
    return get_question_or_404(db, question.id)


def list_questions_for_exam(db: Session, exam_id: uuid.UUID) -> List[PgQuestion]:
    get_exam_or_404(db, exam_id)
    return list(
        db.scalars(
            select(PgQuestion)
            .options(
                selectinload(PgQuestion.reference_answer),
                selectinload(PgQuestion.rubric),
            )
            .where(PgQuestion.examination_id == exam_id)
            .order_by(PgQuestion.created_at.asc())
        ).all()
    )


def get_question_or_404(db: Session, question_id: uuid.UUID) -> PgQuestion:
    q = db.scalar(
        select(PgQuestion)
        .options(
            selectinload(PgQuestion.reference_answer),
            selectinload(PgQuestion.rubric),
        )
        .where(PgQuestion.id == question_id)
    )
    if q is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question with id={question_id} not found.",
        )
    return q


def update_question(
    db: Session,
    question_id: uuid.UUID,
    teacher: PgUser,
    payload: QuestionUpdateRequest,
) -> PgQuestion:
    question = get_question_or_404(db, question_id)
    exam = get_exam_or_404(db, question.examination_id)
    assert_exam_owner(exam, teacher)

    if payload.question_number is not None:
        new_num = _normalize_q_number(payload.question_number)
        if new_num.upper() != question.question_number.upper():
            clash = db.scalar(
                select(PgQuestion).where(
                    PgQuestion.examination_id == exam.id,
                    func.upper(PgQuestion.question_number) == new_num.upper(),
                    PgQuestion.id != question.id,
                )
            )
            if clash is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Question number '{new_num}' already exists in this examination.",
                )
            question.question_number = new_num

    new_max = float(payload.max_marks) if payload.max_marks is not None else float(question.maximum_marks)
    current_rubric = question.rubric.rubric_data if question.rubric else {}
    rubric_input = payload.evaluation_rubric if payload.evaluation_rubric is not None else current_rubric

    if payload.max_marks is not None or payload.evaluation_rubric is not None:
        try:
            normalized_rubric = normalize_rubric_to_dict(rubric_input, new_max)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        max_m = Decimal(str(round(new_max, 2)))
        question.maximum_marks = max_m
        if question.rubric is not None:
            question.rubric.rubric_data = normalized_rubric
            question.rubric.maximum_marks = max_m
        else:
            question.rubric = PgRubric(rubric_data=normalized_rubric, maximum_marks=max_m)

    if payload.description is not None:
        question.question_text = payload.description.strip()
    if payload.reference_answer is not None:
        if question.reference_answer is not None:
            question.reference_answer.reference_answer = payload.reference_answer.strip()
        else:
            question.reference_answer = PgReferenceAnswer(reference_answer=payload.reference_answer.strip())
    if payload.keywords is not None:
        question.keywords = [k.strip() for k in payload.keywords if str(k).strip()]
    if payload.concepts is not None:
        question.concepts = payload.concepts

    db.flush()
    recalculate_exam_totals(db, exam)
    return get_question_or_404(db, question.id)


def delete_question(db: Session, question_id: uuid.UUID, teacher: PgUser) -> None:
    question = get_question_or_404(db, question_id)
    exam = get_exam_or_404(db, question.examination_id)
    assert_exam_owner(exam, teacher)
    try:
        db.delete(question)
        db.flush()
        recalculate_exam_totals(db, exam)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot delete this question because student extracted answers or "
                "evaluations reference it."
            ),
        ) from exc
