"""Pydantic schemas for Answer Sheet Upload and Submission status tracking."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SubmissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    exam_id: int
    student_name: str = ""
    student_roll: str = ""
    exam_title: str = ""
    subject: str = ""
    original_filename: str
    file_size: int
    mime_type: str
    ocr_status: str
    evaluation_status: str
    ocr_confidence: Optional[float] = None
    error_message: str = ""
    submitted_at: datetime
    updated_at: datetime
