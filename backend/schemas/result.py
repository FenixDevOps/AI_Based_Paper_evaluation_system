"""Pydantic schemas for Evaluation workflow and Result Management APIs (UUID-ready)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EvaluateRequest(BaseModel):
    submission_id: uuid.UUID
    force_ocr: bool = Field(default=False)
    dpi: int = Field(default=200, ge=72, le=600)


class QuestionMarkUpdate(BaseModel):
    question_id: uuid.UUID
    awarded_marks: float = Field(..., ge=0.0)
    teacher_note: Optional[str] = Field(default="", max_length=2000)


class ResultUpdateRequest(BaseModel):
    question_marks: Optional[List[QuestionMarkUpdate]] = None
    teacher_comment: Optional[str] = Field(default=None, max_length=3000)
    approval_status: Optional[str] = Field(
        default=None,
        description="pending | approved | manual_review_required",
    )


class ResultResponse(BaseModel):
    id: uuid.UUID
    submission_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    student_roll: str
    exam_id: uuid.UUID
    exam_title: str
    subject: str
    file_name: str
    file_size: int
    submitted_at: datetime
    ocr_status: str
    ocr_confidence: Optional[float]
    evaluation_status: str
    approval_status: str
    question_wise_marks: List[Dict[str, Any]]
    ai_total_marks: float
    total_marks: float
    max_marks: float
    percentage: float
    grade: str
    feedback: List[str]
    teacher_comment: str
    evaluation_confidence: Optional[float]
    requires_manual_review: bool
    manual_review_reasons: List[str]
    modified_by_teacher_id: Optional[uuid.UUID]
    approved_at: Optional[datetime] = None
    audit_history: List[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime
