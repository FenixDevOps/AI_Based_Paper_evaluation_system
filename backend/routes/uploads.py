"""Answer sheet upload, submission tracking, and private signed URL routes (UUID-ready)."""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.pg_models import PgUser
from backend.schemas.upload import SignedDownloadUrlResponse, SubmissionResponse
from backend.services.upload_service import (
    assert_can_view_submission,
    create_submission_upload,
    get_signed_download_url_for_submission,
    get_submission_or_404,
    list_submissions_for_user,
    to_submission_response,
)
from backend.utils.security import get_current_user, require_student

router = APIRouter(tags=["Uploads & Submissions"])


@router.post("/upload", response_model=SubmissionResponse, status_code=status.HTTP_201_CREATED)
async def upload_answer_sheet(
    exam_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    student: PgUser = Depends(require_student),
    db: Session = Depends(get_db),
) -> SubmissionResponse:
    """Securely upload a PDF/JPG/JPEG/PNG student answer sheet."""
    sub = await create_submission_upload(db, student, exam_id, file)
    return to_submission_response(sub)


@router.get("/submissions", response_model=List[SubmissionResponse])
def get_submissions(
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SubmissionResponse]:
    subs = list_submissions_for_user(db, current_user)
    return [to_submission_response(s) for s in subs]


@router.get("/submissions/{submission_id}", response_model=SubmissionResponse)
def get_submission(
    submission_id: uuid.UUID,
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubmissionResponse:
    sub = get_submission_or_404(db, submission_id)
    assert_can_view_submission(sub, current_user)
    return to_submission_response(sub)


@router.get("/submissions/{submission_id}/download-url", response_model=SignedDownloadUrlResponse)
def get_submission_signed_url(
    submission_id: uuid.UUID,
    expires_in: int = Query(default=300, ge=30, le=3600),
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SignedDownloadUrlResponse:
    """Issue a short-lived signed download URL for authorized owners/teachers."""
    return get_signed_download_url_for_submission(
        db, submission_id, current_user, expires_in=expires_in
    )
