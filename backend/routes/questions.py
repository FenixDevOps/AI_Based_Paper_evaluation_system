"""Question management routes."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.question import (
    QuestionCreateRequest,
    QuestionResponse,
    QuestionUpdateRequest,
)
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
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    return QuestionResponse.model_validate(create_question(db, teacher, payload))


@router.get("/{exam_id}", response_model=List[QuestionResponse])
def get_exam_questions(
    exam_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[QuestionResponse]:
    items = list_questions_for_exam(db, exam_id)
    return [QuestionResponse.model_validate(q) for q in items]


@router.put("/{question_id}", response_model=QuestionResponse)
def edit_question(
    question_id: int,
    payload: QuestionUpdateRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    return QuestionResponse.model_validate(
        update_question(db, question_id, teacher, payload)
    )


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_question(
    question_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Response:
    delete_question(db, question_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
