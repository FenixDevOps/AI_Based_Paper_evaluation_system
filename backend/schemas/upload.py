"""Pydantic schemas for Answer Sheet uploads and submissions (UUID-ready)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SubmissionResponse(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    exam_id: uuid.UUID
    student_name: str
    student_roll: str
    exam_title: str
    subject: str
    original_filename: str
    file_size: int
    mime_type: str
    storage_path: str = ""
    ocr_status: str
    evaluation_status: str
    ocr_confidence: Optional[float] = None
    ocr_cleaned_text: str = ""
    error_message: str = ""
    submitted_at: datetime
    updated_at: datetime


class SignedDownloadUrlResponse(BaseModel):
    submission_id: uuid.UUID
    signed_url: str
    expires_in_seconds: int
