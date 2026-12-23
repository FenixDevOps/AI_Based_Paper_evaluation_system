"""Normalized 10-table UUID SQLAlchemy 2.0 ORM models for Supabase PostgreSQL.

Phase 6 – Step 4: Mirrors ``backend/sql/001_schema.sql`` exactly, defining all
foreign keys, safe ``ON DELETE`` rules (``RESTRICT`` on historical/academic data,
``CASCADE`` only on pure child/dependent records, ``SET NULL`` on optional
audit/question references), and bidirectional SQLAlchemy relationships.

Note: Legacy Phase 5 integer-PK models remain temporarily untouched until
Step 9 switches all FastAPI routes and services atomically to this schema.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class PgBase(DeclarativeBase):
    """Declarative base aligned with the Supabase PostgreSQL 10-table UUID schema."""


JSONType = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PgUser(PgBase):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('teacher', 'student')", name="ck_users_role"),
        CheckConstraint("length(trim(full_name)) >= 2", name="ck_users_full_name_len"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    institution: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    identifier: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    # One teacher -> many examinations (RESTRICT: never wipe exam history)
    examinations: Mapped[List["PgExamination"]] = relationship(
        "PgExamination",
        back_populates="teacher",
        passive_deletes=True,
    )
    # One student -> many answer sheets (RESTRICT: preserve submissions)
    answer_sheets: Mapped[List["PgAnswerSheet"]] = relationship(
        "PgAnswerSheet",
        back_populates="student",
        passive_deletes=True,
    )
    # One student -> many results (RESTRICT: preserve academic records)
    results: Mapped[List["PgResult"]] = relationship(
        "PgResult",
        foreign_keys="PgResult.student_id",
        back_populates="student",
        passive_deletes=True,
    )
    # One teacher -> many approved results (SET NULL if teacher account removed)
    approved_results: Mapped[List["PgResult"]] = relationship(
        "PgResult",
        foreign_keys="PgResult.approved_by",
        back_populates="approver",
        passive_deletes=True,
    )


class PgExamination(PgBase):
    __tablename__ = "examinations"
    __table_args__ = (
        CheckConstraint("duration > 0 AND duration <= 600", name="ck_examinations_duration"),
        CheckConstraint("total_marks >= 0", name="ck_examinations_total_marks"),
        CheckConstraint("number_of_questions >= 0", name="ck_examinations_num_questions"),
        CheckConstraint("enrolled_students >= 0", name="ck_examinations_enrolled"),
        CheckConstraint(
            "status IN ('draft', 'upcoming', 'active', 'completed', 'archived')",
            name="ck_examinations_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_examinations_teacher", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False, default="CS101")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    semester: Mapped[str] = mapped_column(String(64), nullable=False, default="Semester V")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    examination_date: Mapped[str] = mapped_column(String(32), nullable=False)
    due_date: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    duration: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    total_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    number_of_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    enrolled_students: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="upcoming", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    teacher: Mapped["PgUser"] = relationship("PgUser", back_populates="examinations")
    questions: Mapped[List["PgQuestion"]] = relationship(
        "PgQuestion",
        back_populates="examination",
        order_by="PgQuestion.created_at",
        passive_deletes=True,
    )
    answer_sheets: Mapped[List["PgAnswerSheet"]] = relationship(
        "PgAnswerSheet",
        back_populates="examination",
        passive_deletes=True,
    )
    results: Mapped[List["PgResult"]] = relationship(
        "PgResult",
        back_populates="examination",
        passive_deletes=True,
    )


class PgQuestion(PgBase):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("examination_id", "question_number", name="uq_questions_exam_number"),
        CheckConstraint("maximum_marks > 0 AND maximum_marks <= 200", name="ck_questions_max_marks"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    examination_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("examinations.id", name="fk_questions_examination", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    question_number: Mapped[str] = mapped_column(String(24), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    keywords: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    concepts: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    examination: Mapped["PgExamination"] = relationship("PgExamination", back_populates="questions")
    # 1-to-1 dependent answer & rubric (safe CASCADE)
    reference_answer: Mapped[Optional["PgReferenceAnswer"]] = relationship(
        "PgReferenceAnswer",
        back_populates="question",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    rubric: Mapped[Optional["PgRubric"]] = relationship(
        "PgRubric",
        back_populates="question",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Historical references (RESTRICT / SET NULL)
    extracted_answers: Mapped[List["PgExtractedAnswer"]] = relationship(
        "PgExtractedAnswer",
        back_populates="question",
        passive_deletes=True,
    )
    evaluations: Mapped[List["PgEvaluation"]] = relationship(
        "PgEvaluation",
        back_populates="question",
        passive_deletes=True,
    )
    feedback_items: Mapped[List["PgFeedback"]] = relationship(
        "PgFeedback",
        back_populates="question",
        passive_deletes=True,
    )


class PgReferenceAnswer(PgBase):
    __tablename__ = "reference_answers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", name="fk_reference_answers_question", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    question: Mapped["PgQuestion"] = relationship("PgQuestion", back_populates="reference_answer")


class PgRubric(PgBase):
    __tablename__ = "rubrics"
    __table_args__ = (
        CheckConstraint("maximum_marks > 0 AND maximum_marks <= 200", name="ck_rubrics_max_marks"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", name="fk_rubrics_question", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    rubric_data: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    question: Mapped["PgQuestion"] = relationship("PgQuestion", back_populates="rubric")


class PgAnswerSheet(PgBase):
    __tablename__ = "answer_sheets"
    __table_args__ = (
        CheckConstraint("file_size > 0", name="ck_answer_sheets_file_size"),
        CheckConstraint(
            "ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1)",
            name="ck_answer_sheets_ocr_conf",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_answer_sheets_student", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    examination_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("examinations.id", name="fk_answer_sheets_examination", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_type: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    upload_status: Mapped[str] = mapped_column(String(48), nullable=False, default="Uploaded")
    ocr_status: Mapped[str] = mapped_column(String(48), nullable=False, default="Uploaded")
    evaluation_status: Mapped[str] = mapped_column(String(48), nullable=False, default="Uploaded", index=True)
    ocr_confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    ocr_raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ocr_cleaned_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ocr_extracted_json: Mapped[Optional[Any]] = mapped_column(JSONType, nullable=True)
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    student: Mapped["PgUser"] = relationship("PgUser", back_populates="answer_sheets")
    examination: Mapped["PgExamination"] = relationship("PgExamination", back_populates="answer_sheets")
    # Extracted OCR rows are re-runnable derivatives of the answer sheet (CASCADE)
    extracted_answers: Mapped[List["PgExtractedAnswer"]] = relationship(
        "PgExtractedAnswer",
        back_populates="answer_sheet",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Evaluations & final results are historical records (RESTRICT)
    evaluations: Mapped[List["PgEvaluation"]] = relationship(
        "PgEvaluation",
        back_populates="answer_sheet",
        passive_deletes=True,
    )
    result: Mapped[Optional["PgResult"]] = relationship(
        "PgResult",
        back_populates="answer_sheet",
        uselist=False,
        passive_deletes=True,
    )


class PgExtractedAnswer(PgBase):
    __tablename__ = "extracted_answers"
    __table_args__ = (
        UniqueConstraint("answer_sheet_id", "question_id", name="uq_extracted_answers_sheet_question"),
        CheckConstraint("page_number IS NULL OR page_number >= 1", name="ck_extracted_answers_page"),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="ck_extracted_answers_conf",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    answer_sheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answer_sheets.id", name="fk_extracted_answers_sheet", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", name="fk_extracted_answers_question", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(48), nullable=False, default="extracted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    answer_sheet: Mapped["PgAnswerSheet"] = relationship("PgAnswerSheet", back_populates="extracted_answers")
    question: Mapped["PgQuestion"] = relationship("PgQuestion", back_populates="extracted_answers")


class PgEvaluation(PgBase):
    __tablename__ = "evaluations"
    __table_args__ = (
        UniqueConstraint("answer_sheet_id", "question_id", name="uq_evaluations_sheet_question"),
        CheckConstraint("maximum_marks > 0", name="ck_evaluations_max_marks"),
        CheckConstraint(
            "original_ai_marks >= 0 AND original_ai_marks <= maximum_marks",
            name="ck_evaluations_original_ai_marks",
        ),
        CheckConstraint(
            "awarded_marks >= 0 AND awarded_marks <= maximum_marks",
            name="ck_evaluations_awarded_marks",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    answer_sheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answer_sheets.id", name="fk_evaluations_sheet", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", name="fk_evaluations_question", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    original_ai_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    awarded_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    similarity_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    keyword_coverage: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    concept_coverage: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    matched_keywords: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    missing_keywords: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    rubric_evaluation: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    evaluation_confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feedback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    teacher_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evaluation_status: Mapped[str] = mapped_column(String(48), nullable=False, default="evaluated", index=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    answer_sheet: Mapped["PgAnswerSheet"] = relationship("PgAnswerSheet", back_populates="evaluations")
    question: Mapped["PgQuestion"] = relationship("PgQuestion", back_populates="evaluations")


class PgResult(PgBase):
    __tablename__ = "results"
    __table_args__ = (
        CheckConstraint("total_marks >= 0", name="ck_results_total_marks"),
        CheckConstraint("maximum_marks >= 0", name="ck_results_max_marks"),
        CheckConstraint("original_ai_marks >= 0", name="ck_results_original_ai_marks"),
        CheckConstraint("final_marks >= 0", name="ck_results_final_marks"),
        CheckConstraint("percentage >= 0 AND percentage <= 100", name="ck_results_percentage"),
        CheckConstraint(
            "approval_status IN ('pending', 'approved', 'manual_review_required')",
            name="ck_results_approval_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    answer_sheet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answer_sheets.id", name="fk_results_sheet", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_results_student", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    examination_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("examinations.id", name="fk_results_examination", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    total_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    grade: Mapped[str] = mapped_column(String(8), nullable=False, default="F")
    approval_status: Mapped[str] = mapped_column(String(48), nullable=False, default="pending", index=True)
    original_ai_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    final_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    evaluation_confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    manual_review_reasons: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    teacher_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    audit_history: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_results_approved_by", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    answer_sheet: Mapped["PgAnswerSheet"] = relationship("PgAnswerSheet", back_populates="result")
    student: Mapped["PgUser"] = relationship("PgUser", foreign_keys=[student_id], back_populates="results")
    examination: Mapped["PgExamination"] = relationship("PgExamination", back_populates="results")
    approver: Mapped[Optional["PgUser"]] = relationship(
        "PgUser", foreign_keys=[approved_by], back_populates="approved_results"
    )
    feedback_items: Mapped[List["PgFeedback"]] = relationship(
        "PgFeedback",
        back_populates="result",
        passive_deletes=True,
    )


class PgFeedback(PgBase):
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint(
            "feedback_type IN ('ai', 'teacher', 'manual_review', 'system')",
            name="ck_feedback_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("results.id", name="fk_feedback_result", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", name="fk_feedback_question", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    feedback_text: Mapped[str] = mapped_column(Text, nullable=False)
    feedback_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ai")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    result: Mapped["PgResult"] = relationship("PgResult", back_populates="feedback_items")
    question: Mapped[Optional["PgQuestion"]] = relationship("PgQuestion", back_populates="feedback_items")
