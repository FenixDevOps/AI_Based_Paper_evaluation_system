"""Question management routes (UUID-ready)."""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.pg_models import PgUser
from backend.schemas.question import (
    QuestionCreateRequest,
    QuestionResponse,
    QuestionUpdateRequest,
)
from backend.services.exam_service import get_exam_or_404, to_question_response
from backend.services.question_service import (
    create_question,
    delete_question,
    list_questions_for_exam,
    update_question,
)
from backend.utils.security import get_current_user, require_teacher

router = APIRouter(prefix="/questions", tags=["Questions"])


@router.post("", response_model=QuestionResponse, status_code=status.HTTP_201_CREATED)
def add_question(
    payload: QuestionCreateRequest,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    return to_question_response(create_question(db, teacher, payload), include_solution=True)


@router.get("/{exam_id}", response_model=List[QuestionResponse])
def get_exam_questions(
    exam_id: uuid.UUID,
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[QuestionResponse]:
    exam = get_exam_or_404(db, exam_id)
    include_sol = current_user.role == "teacher" and exam.teacher_id == current_user.id
    items = list_questions_for_exam(db, exam_id)
    return [to_question_response(q, include_solution=include_sol) for q in items]


@router.put("/{question_id}", response_model=QuestionResponse)
def edit_question(
    question_id: uuid.UUID,
    payload: QuestionUpdateRequest,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    return to_question_response(update_question(db, question_id, teacher, payload), include_solution=True)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_question(
    question_id: uuid.UUID,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Response:
    delete_question(db, question_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
