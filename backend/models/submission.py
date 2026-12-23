"""SQLAlchemy Submission ORM model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("examinations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="")

    # Status lifecycle:
    # Uploaded | Processing | OCR completed | Evaluation completed | Manual review required | Failed
    ocr_status: Mapped[str] = mapped_column(String(48), nullable=False, default="Uploaded")
    evaluation_status: Mapped[str] = mapped_column(String(48), nullable=False, default="Uploaded", index=True)

    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ocr_raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ocr_cleaned_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ocr_extracted_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")

    submitted_at: Mapped[datetime] = mapped_column(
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

    student = relationship("User", back_populates="submissions")
    examination = relationship("Examination", back_populates="submissions")
    result = relationship("Result", back_populates="submission", uselist=False, cascade="all, delete-orphan")
