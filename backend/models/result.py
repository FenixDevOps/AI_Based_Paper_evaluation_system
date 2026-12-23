"""SQLAlchemy Result ORM model with original AI marks preservation and audit history."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class Result(Base):
    __tablename__ = "results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    question_wise_marks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ai_total_marks: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_marks: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    grade: Mapped[str] = mapped_column(String(8), nullable=False, default="F")
    feedback: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    teacher_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")

    evaluation_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    manual_review_reasons: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    # Approval lifecycle: pending | approved | manual_review_required
    approval_status: Mapped[str] = mapped_column(String(48), nullable=False, default="pending", index=True)
    modified_by_teacher_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    audit_history: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    submission = relationship("Submission", back_populates="result")
