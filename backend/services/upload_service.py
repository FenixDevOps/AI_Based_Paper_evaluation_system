"""Answer sheet upload service (Supabase Storage in cloud; local fallback in tests)."""

from __future__ import annotations

import uuid
from typing import List

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.config import get_settings
from backend.models.pg_models import PgAnswerSheet, PgExamination, PgUser
from backend.schemas.upload import SignedDownloadUrlResponse, SubmissionResponse
from backend.services.exam_service import get_exam_or_404
from backend.services.storage_service import (
    StorageServiceError,
    create_signed_download_url,
    delete_answer_sheet,
    validate_and_upload_to_supabase,
)
from backend.utils.file_handler import save_validated_upload


def use_supabase_storage() -> bool:
    """Use private Supabase Storage when connected to PostgreSQL with service key."""
    settings = get_settings()
    return settings.is_postgres and settings.has_supabase_config


def to_submission_response(sub: PgAnswerSheet) -> SubmissionResponse:
    return SubmissionResponse(
        id=sub.id,
        student_id=sub.student_id,
        exam_id=sub.examination_id,
        student_name=sub.student.full_name if sub.student else "",
        student_roll=sub.student.identifier if sub.student else "",
        exam_title=sub.examination.title if sub.examination else "",
        subject=sub.examination.subject if sub.examination else "",
        original_filename=sub.original_filename,
        file_size=sub.file_size,
        mime_type=sub.file_type,
        storage_path=sub.storage_path,
        ocr_status=sub.ocr_status,
        evaluation_status=sub.evaluation_status,
        ocr_confidence=float(sub.ocr_confidence) if sub.ocr_confidence is not None else None,
        ocr_cleaned_text=sub.ocr_cleaned_text or "",
        error_message=sub.error_message,
        submitted_at=sub.uploaded_at,
        updated_at=sub.updated_at,
    )


async def create_submission_upload(
    db: Session,
    student: PgUser,
    exam_id: uuid.UUID,
    file: UploadFile,
) -> PgAnswerSheet:
    exam = get_exam_or_404(db, exam_id)

    if exam.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"This examination is not open for submissions (current status: {exam.status}).",
        )

    existing_sub = db.scalar(
        select(PgAnswerSheet).where(
            PgAnswerSheet.student_id == student.id,
            PgAnswerSheet.examination_id == exam.id,
        )
    )
    if existing_sub is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted an answer sheet for this examination.",
        )

    uploaded_to_cloud = False

    if use_supabase_storage():
        original_name, stored_filename, storage_path, size_bytes, mime_type = (
            await validate_and_upload_to_supabase(
                file,
                exam_id=str(exam.id),
                student_id=str(student.id),
            )
        )
        uploaded_to_cloud = True
    else:
        original_name, stored_filename, dest_path, size_bytes, mime_type = (
            await save_validated_upload(file)
        )
        storage_path = str(dest_path)

    submission = PgAnswerSheet(
        student_id=student.id,
        examination_id=exam.id,
        original_filename=original_name,
        stored_filename=stored_filename,
        storage_path=storage_path,
        file_size=size_bytes,
        file_type=mime_type,
        upload_status="Uploaded",
        ocr_status="Uploaded",
        evaluation_status="Uploaded",
    )
    try:
        db.add(submission)
        db.commit()
        db.refresh(submission)
    except Exception:
        db.rollback()
        if uploaded_to_cloud:
            try:
                delete_answer_sheet(storage_path)
            except StorageServiceError:
                pass
        raise

    return get_submission_or_404(db, submission.id)


def get_submission_or_404(db: Session, submission_id: uuid.UUID) -> PgAnswerSheet:
    sub = db.scalar(
        select(PgAnswerSheet)
        .options(joinedload(PgAnswerSheet.student), joinedload(PgAnswerSheet.examination))
        .where(PgAnswerSheet.id == submission_id)
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission with id={submission_id} not found.",
        )
    return sub


def assert_can_view_submission(sub: PgAnswerSheet, user: PgUser) -> None:
    if user.role == "student" and sub.student_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own submissions.",
        )
    if user.role == "teacher" and sub.examination.teacher_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this submission.",
        )


def list_submissions_for_user(db: Session, user: PgUser) -> List[PgAnswerSheet]:
    stmt = (
        select(PgAnswerSheet)
        .options(joinedload(PgAnswerSheet.student), joinedload(PgAnswerSheet.examination))
        .order_by(PgAnswerSheet.uploaded_at.desc())
    )
    if user.role == "student":
        stmt = stmt.where(PgAnswerSheet.student_id == user.id)
    else:
        stmt = stmt.join(PgExamination).where(PgExamination.teacher_id == user.id)
    return list(db.scalars(stmt).all())


def get_signed_download_url_for_submission(
    db: Session,
    submission_id: uuid.UUID,
    user: PgUser,
    *,
    expires_in: int = 300,
) -> SignedDownloadUrlResponse:
    sub = get_submission_or_404(db, submission_id)
    assert_can_view_submission(sub, user)
    if not sub.storage_path.startswith("exams/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signed URLs are only available for files stored in Supabase Storage.",
        )
    try:
        signed_url = create_signed_download_url(sub.storage_path, expires_in=expires_in)
    except StorageServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not generate signed download URL: {exc}",
        ) from exc
    return SignedDownloadUrlResponse(
        submission_id=sub.id,
        signed_url=signed_url,
        expires_in_seconds=expires_in,
    )
