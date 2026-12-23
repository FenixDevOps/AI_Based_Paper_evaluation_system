"""Examination management routes (UUID-ready)."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.pg_models import PgUser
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
    to_exam_response,
    update_exam,
)
from backend.utils.security import get_current_user, require_teacher

router = APIRouter(prefix="/exams", tags=["Examinations"])


@router.post("", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_examination(
    payload: ExamCreateRequest,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ExamResponse:
    exam = create_exam(db, teacher, payload)
    return to_exam_response(get_exam_or_404(db, exam.id), include_solutions=True)


@router.get("", response_model=ExamListResponse)
def get_examinations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    subject: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: PgUser = Depends(get_current_user),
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
    include_sol = current_user.role == "teacher"
    return ExamListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[to_exam_response(i, include_solutions=include_sol) for i in items],
    )


@router.get("/{exam_id}", response_model=ExamResponse)
def get_examination(
    exam_id: uuid.UUID,
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExamResponse:
    exam = get_exam_or_404(db, exam_id)
    include_sol = current_user.role == "teacher" and exam.teacher_id == current_user.id
    return to_exam_response(exam, include_solutions=include_sol)


@router.put("/{exam_id}", response_model=ExamResponse)
def update_examination(
    exam_id: uuid.UUID,
    payload: ExamUpdateRequest,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ExamResponse:
    return to_exam_response(update_exam(db, exam_id, teacher, payload), include_solutions=True)


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_examination(
    exam_id: uuid.UUID,
    teacher: PgUser = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Response:
    delete_exam(db, exam_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
