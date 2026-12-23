"""Initial 10-table normalized UUID PostgreSQL schema.

Revision ID: 0001_initial_uuid_schema
Revises: None
Create Date: 2026-12-23
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_uuid_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA_SQL = Path(__file__).resolve().parents[2] / "sql" / "001_schema.sql"


def upgrade() -> None:
    sql_text = SCHEMA_SQL.read_text(encoding="utf-8")
    op.execute(sql_text)


def downgrade() -> None:
    # Safe ordered drop only for clean dev rollbacks (never run in production with real data)
    for table in (
        "feedback",
        "results",
        "evaluations",
        "extracted_answers",
        "answer_sheets",
        "rubrics",
        "reference_answers",
        "questions",
        "examinations",
        "users",
    ):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE")
    op.execute("DROP FUNCTION IF EXISTS public.set_updated_at()")
