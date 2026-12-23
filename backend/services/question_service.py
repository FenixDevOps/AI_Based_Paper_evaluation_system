"""Question management service layer with rubric validation and total sync."""

from __future__ import annotations

import re
from typing import List

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.question import Question
from backend.models.user import User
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
    teacher: User,
    payload: QuestionCreateRequest,
) -> Question:
    exam = get_exam_or_404(db, payload.exam_id)
    assert_exam_owner(exam, teacher)

    q_num = _normalize_q_number(payload.question_number)
    duplicate = db.scalar(
        select(Question).where(
            Question.exam_id == exam.id,
            func.upper(Question.question_number) == q_num.upper(),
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

    question = Question(
        exam_id=exam.id,
        question_number=q_num,
        description=payload.description.strip(),
        max_marks=round(float(payload.max_marks), 2),
        reference_answer=payload.reference_answer.strip(),
        evaluation_rubric=rubric_dict,
        keywords=[k.strip() for k in payload.keywords if str(k).strip()],
        concepts=payload.concepts or [],
    )
    db.add(question)
    db.flush()
    recalculate_exam_totals(db, exam)
    db.refresh(question)
    return question


def list_questions_for_exam(db: Session, exam_id: int) -> List[Question]:
    get_exam_or_404(db, exam_id)
    return list(
        db.scalars(
            select(Question)
            .where(Question.exam_id == exam_id)
            .order_by(Question.id.asc())
        ).all()
    )


def get_question_or_404(db: Session, question_id: int) -> Question:
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question with id={question_id} not found.",
        )
    return q


def update_question(
    db: Session,
    question_id: int,
    teacher: User,
    payload: QuestionUpdateRequest,
) -> Question:
    question = get_question_or_404(db, question_id)
    exam = get_exam_or_404(db, question.exam_id)
    assert_exam_owner(exam, teacher)

    if payload.question_number is not None:
        new_num = _normalize_q_number(payload.question_number)
        if new_num.upper() != question.question_number.upper():
            clash = db.scalar(
                select(Question).where(
                    Question.exam_id == exam.id,
                    func.upper(Question.question_number) == new_num.upper(),
                    Question.id != question.id,
                )
            )
            if clash is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Question number '{new_num}' already exists in this examination.",
                )
            question.question_number = new_num

    new_max = float(payload.max_marks) if payload.max_marks is not None else float(question.max_marks)
    rubric_input = (
        payload.evaluation_rubric
        if payload.evaluation_rubric is not None
        else question.evaluation_rubric
    )
    if payload.max_marks is not None or payload.evaluation_rubric is not None:
        try:
            question.evaluation_rubric = normalize_rubric_to_dict(rubric_input, new_max)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        question.max_marks = round(new_max, 2)

    if payload.description is not None:
        question.description = payload.description.strip()
    if payload.reference_answer is not None:
        question.reference_answer = payload.reference_answer.strip()
    if payload.keywords is not None:
        question.keywords = [k.strip() for k in payload.keywords if str(k).strip()]
    if payload.concepts is not None:
        question.concepts = payload.concepts

    db.flush()
    recalculate_exam_totals(db, exam)
    db.refresh(question)
    return question


def delete_question(db: Session, question_id: int, teacher: User) -> None:
    question = get_question_or_404(db, question_id)
    exam = get_exam_or_404(db, question.exam_id)
    assert_exam_owner(exam, teacher)
    db.delete(question)
    db.flush()
    recalculate_exam_totals(db, exam)
