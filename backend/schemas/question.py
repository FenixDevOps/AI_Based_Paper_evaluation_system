"""Pydantic schemas for Question Management APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class QuestionCreateRequest(BaseModel):
    exam_id: int = Field(..., ge=1)
    question_number: str = Field(..., min_length=1, max_length=24)
    description: str = Field(..., min_length=3, max_length=4000)
    max_marks: float = Field(..., gt=0.0, le=200.0)
    reference_answer: str = Field(..., min_length=3, max_length=10000)
    evaluation_rubric: Union[Dict[str, float], List[Dict[str, Any]]]
    keywords: List[str] = Field(default_factory=list)
    concepts: List[Any] = Field(default_factory=list)


class QuestionUpdateRequest(BaseModel):
    question_number: Optional[str] = Field(default=None, min_length=1, max_length=24)
    description: Optional[str] = Field(default=None, min_length=3, max_length=4000)
    max_marks: Optional[float] = Field(default=None, gt=0.0, le=200.0)
    reference_answer: Optional[str] = Field(default=None, min_length=3, max_length=10000)
    evaluation_rubric: Optional[Union[Dict[str, float], List[Dict[str, Any]]]] = None
    keywords: Optional[List[str]] = None
    concepts: Optional[List[Any]] = None


class QuestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    question_number: str
    description: str
    max_marks: float
    reference_answer: str
    evaluation_rubric: Dict[str, float]
    keywords: List[str]
    concepts: List[Any]
    created_at: datetime
