"""Pydantic schemas for Examination CRUD APIs."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.question import QuestionResponse


class ExamCreateRequest(BaseModel):
    code: str = Field(default="CS101", min_length=2, max_length=32)
    title: str = Field(..., min_length=3, max_length=200)
    subject: str = Field(..., min_length=2, max_length=120)
    semester: str = Field(default="Semester V", max_length=64)
    description: str = Field(default="", max_length=2000)
    exam_date: str = Field(..., min_length=4, max_length=32)
    due_date: Optional[str] = Field(default=None, max_length=32)
    duration_minutes: int = Field(default=60, ge=5, le=600)
    total_marks: float = Field(default=0.0, ge=0.0)
    number_of_questions: int = Field(default=0, ge=0)
    enrolled_students: int = Field(default=0, ge=0)
    status: str = Field(default="upcoming")


class ExamUpdateRequest(BaseModel):
    code: Optional[str] = Field(default=None, min_length=2, max_length=32)
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    subject: Optional[str] = Field(default=None, min_length=2, max_length=120)
    semester: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = Field(default=None, max_length=2000)
    exam_date: Optional[str] = Field(default=None, max_length=32)
    due_date: Optional[str] = Field(default=None, max_length=32)
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=600)
    total_marks: Optional[float] = Field(default=None, ge=0.0)
    number_of_questions: Optional[int] = Field(default=None, ge=0)
    enrolled_students: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = Field(default=None)


class ExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    teacher_id: int
    code: str
    title: str
    subject: str
    semester: str
    description: str
    exam_date: str
    due_date: str
    duration_minutes: int
    total_marks: float
    number_of_questions: int
    enrolled_students: int
    status: str
    created_at: datetime
    updated_at: datetime
    questions: List[QuestionResponse] = Field(default_factory=list)


class ExamListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[ExamResponse]
