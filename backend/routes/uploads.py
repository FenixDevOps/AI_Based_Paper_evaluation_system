"""Answer sheet upload and submission tracking routes."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.upload import SubmissionResponse
from backend.services.upload_service import (
    create_submission_upload,
    get_submission_or_404,
    list_submissions_for_user,
    to_submission_response,
)
from backend.utils.security import get_current_user, require_student

router = APIRouter(tags=["Uploads & Submissions"])


@router.post("/upload", response_model=SubmissionResponse, status_code=status.HTTP_201_CREATED)
async def upload_answer_sheet(
    exam_id: int = Form(..., ge=1),
    file: UploadFile = File(...),
    student: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> SubmissionResponse:
    """Securely upload a PDF/JPG/JPEG/PNG student answer sheet."""
    sub = await create_submission_upload(db, student, exam_id, file)
    return to_submission_response(sub)


@router.get("/submissions", response_model=List[SubmissionResponse])
def get_submissions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SubmissionResponse]:
    subs = list_submissions_for_user(db, current_user)
    return [to_submission_response(s) for s in subs]


@router.get("/submissions/{submission_id}", response_model=SubmissionResponse)
def get_submission(
    submission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubmissionResponse:
    sub = get_submission_or_404(db, submission_id)
    if current_user.role == "student" and sub.student_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own submissions.",
        )
    if current_user.role == "teacher" and sub.examination.teacher_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this submission.",
        )
    return to_submission_response(sub)
