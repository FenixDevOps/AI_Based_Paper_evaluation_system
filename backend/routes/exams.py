"""Examination management routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.exam import (
    ExamCreateRequest,
    ExamListResponse,
    ExamResponse,
    ExamUpdateRequest,
)
from backend.services.exam_service import (
    create_exam,
    delete_exam,
    get_exam_or_404,
    list_exams,
    update_exam,
)
from backend.utils.security import get_current_user, require_teacher

router = APIRouter(prefix="/exams", tags=["Examinations"])


@router.post("", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_examination(
    payload: ExamCreateRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ExamResponse:
    exam = create_exam(db, teacher, payload)
    return ExamResponse.model_validate(get_exam_or_404(db, exam.id))


@router.get("", response_model=ExamListResponse)
def get_examinations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    subject: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExamListResponse:
    total, items = list_exams(
        db,
        current_user,
        status_filter=status_filter,
        subject_filter=subject,
        search=search,
        limit=limit,
        offset=offset,
    )
    return ExamListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[ExamResponse.model_validate(i) for i in items],
    )


@router.get("/{exam_id}", response_model=ExamResponse)
def get_examination(
    exam_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExamResponse:
    return ExamResponse.model_validate(get_exam_or_404(db, exam_id))


@router.put("/{exam_id}", response_model=ExamResponse)
def update_examination(
    exam_id: int,
    payload: ExamUpdateRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ExamResponse:
    return ExamResponse.model_validate(update_exam(db, exam_id, teacher, payload))


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_examination(
    exam_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Response:
    delete_exam(db, exam_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
