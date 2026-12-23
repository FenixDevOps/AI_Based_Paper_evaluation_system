"""Answer sheet upload and submission retrieval service layer."""

from __future__ import annotations

from typing import List

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.models.exam import Examination
from backend.models.submission import Submission
from backend.models.user import User
from backend.schemas.upload import SubmissionResponse
from backend.services.exam_service import get_exam_or_404
from backend.utils.file_handler import save_validated_upload


def to_submission_response(sub: Submission) -> SubmissionResponse:
    return SubmissionResponse(
        id=sub.id,
        student_id=sub.student_id,
        exam_id=sub.exam_id,
        student_name=sub.student.full_name if sub.student else "",
        student_roll=sub.student.identifier if sub.student else "",
        exam_title=sub.examination.title if sub.examination else "",
        subject=sub.examination.subject if sub.examination else "",
        original_filename=sub.original_filename,
        file_size=sub.file_size,
        mime_type=sub.mime_type,
        ocr_status=sub.ocr_status,
        evaluation_status=sub.evaluation_status,
        ocr_confidence=sub.ocr_confidence,
        error_message=sub.error_message,
        submitted_at=sub.submitted_at,
        updated_at=sub.updated_at,
    )


async def create_submission_upload(
    db: Session,
    student: User,
    exam_id: int,
    file: UploadFile,
) -> Submission:
    exam = get_exam_or_404(db, exam_id)
    original_name, stored_filename, dest_path, size_bytes, mime_type = (
        await save_validated_upload(file)
    )

    submission = Submission(
        student_id=student.id,
        exam_id=exam.id,
        original_filename=original_name,
        stored_filename=stored_filename,
        file_path=str(dest_path),
        file_size=size_bytes,
        mime_type=mime_type,
        ocr_status="Uploaded",
        evaluation_status="Uploaded",
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return db.scalar(
        select(Submission)
        .options(joinedload(Submission.student), joinedload(Submission.examination))
        .where(Submission.id == submission.id)
    )  # type: ignore[return-value]


def get_submission_or_404(db: Session, submission_id: int) -> Submission:
    sub = db.scalar(
        select(Submission)
        .options(joinedload(Submission.student), joinedload(Submission.examination))
        .where(Submission.id == submission_id)
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission with id={submission_id} not found.",
        )
    return sub


def list_submissions_for_user(db: Session, user: User) -> List[Submission]:
    stmt = (
        select(Submission)
        .options(joinedload(Submission.student), joinedload(Submission.examination))
        .order_by(Submission.submitted_at.desc())
    )
    if user.role == "student":
        stmt = stmt.where(Submission.student_id == user.id)
    else:
        stmt = stmt.join(Examination).where(Examination.teacher_id == user.id)
    return list(db.scalars(stmt).all())
