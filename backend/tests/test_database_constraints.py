"""Tests for normalized 10-table UUID constraints, relationships, RESTRICT, and rollback."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import transactional_session
from backend.models.pg_models import (
    PgAnswerSheet,
    PgEvaluation,
    PgExamination,
    PgFeedback,
    PgQuestion,
    PgReferenceAnswer,
    PgResult,
    PgRubric,
    PgUser,
)


def test_constraints_and_relationships(test_engine):
    with Session(test_engine) as db:
        t = PgUser(full_name="Prof A", email="pa@test.edu", password_hash="h", role="teacher")
        s = PgUser(full_name="Stu A", email="sa@test.edu", password_hash="h", role="student")
        ex = PgExamination(
            teacher=t, code="C1", title="Exam 1", subject="DBMS",
            examination_date="2026-12-30", duration=60, status="active",
        )
        q = PgQuestion(
            examination=ex, question_number="Q1", question_text="Explain DBMS.",
            maximum_marks=Decimal("10.00"),
            reference_answer=PgReferenceAnswer(reference_answer="Ref."),
            rubric=PgRubric(rubric_data={"Def": 10}, maximum_marks=Decimal("10.00")),
        )
        sh = PgAnswerSheet(
            student=s, examination=ex, storage_path="local/a.pdf",
            original_filename="a.pdf", stored_filename="u1.pdf", file_size=500,
        )
        ev = PgEvaluation(
            answer_sheet=sh, question=q,
            original_ai_marks=Decimal("8.00"), awarded_marks=Decimal("8.00"),
            maximum_marks=Decimal("10.00"),
        )
        res = PgResult(
            answer_sheet=sh, student=s, examination=ex, approver=t,
            total_marks=Decimal("8.00"), maximum_marks=Decimal("10.00"),
            original_ai_marks=Decimal("8.00"), final_marks=Decimal("8.00"),
            percentage=Decimal("80.00"), grade="A", approval_status="approved",
        )
        fb = PgFeedback(result=res, question=q, feedback_text="Good", feedback_type="teacher")
        db.add_all([t, s, ex, q, sh, ev, res, fb])
        db.commit()

        # Navigate full relationship graph
        assert len(t.examinations) == 1
        assert len(ex.questions) == 1
        assert q.reference_answer.reference_answer == "Ref."
        assert q.rubric.rubric_data == {"Def": 10}
        assert len(sh.evaluations) == 1
        assert sh.result.approver.id == t.id
        assert len(res.feedback_items) == 1

        # Unique email enforced
        with pytest.raises(IntegrityError):
            sp = db.begin_nested()
            db.add(PgUser(full_name="Dup", email="pa@test.edu", password_hash="h", role="student"))
            db.flush()
            sp.commit()
        db.rollback()

        # CHECK constraint rejects invalid role
        with pytest.raises(IntegrityError):
            sp = db.begin_nested()
            db.add(PgUser(full_name="Bad", email="bad@test.edu", password_hash="h", role="admin"))
            db.flush()
            sp.commit()
        db.rollback()

        # CHECK constraint rejects awarded_marks > maximum_marks
        with pytest.raises(IntegrityError):
            sp = db.begin_nested()
            q2 = PgQuestion(
                examination_id=ex.id, question_number="Q2", question_text="Q2?",
                maximum_marks=Decimal("5.00"),
            )
            db.add(q2)
            db.flush()
            db.add(PgEvaluation(
                answer_sheet_id=sh.id, question_id=q2.id,
                original_ai_marks=Decimal("0"), awarded_marks=Decimal("9.00"),
                maximum_marks=Decimal("5.00"),
            ))
            db.flush()
            sp.commit()
        db.rollback()

        # ON DELETE RESTRICT prevents deleting exam with dependent records
        with pytest.raises(IntegrityError):
            sp = db.begin_nested()
            db.delete(ex)
            db.flush()
            sp.commit()
        db.rollback()


def test_transactional_session_rolls_back_on_error(test_engine):
    with pytest.raises(RuntimeError):
        with transactional_session(bind_engine=test_engine) as db:
            db.add(PgUser(full_name="Roll Back", email="rb@test.edu", password_hash="h", role="student"))
            db.flush()
            raise RuntimeError("boom")

    with Session(test_engine) as db:
        assert db.scalar(select(PgUser).where(PgUser.email == "rb@test.edu")) is None
