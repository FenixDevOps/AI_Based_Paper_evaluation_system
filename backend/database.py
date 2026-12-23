"""SQLAlchemy 2.0 database engine, pooling, session, and transaction helpers.

Connects to Supabase PostgreSQL via ``psycopg`` when ``DATABASE_URL`` is set
in ``backend/.env``, and cleanly falls back to SQLite for isolated local tests.
Never logs or exposes database credentials.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Dict, Generator, Optional

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for legacy Phase 5 ORM models."""


settings = get_settings()
_is_sqlite = settings.database_url.startswith("sqlite")
_is_postgres = settings.is_postgres

EXPECTED_PG_TABLES = {
    "users",
    "examinations",
    "questions",
    "reference_answers",
    "rubrics",
    "answer_sheets",
    "extracted_answers",
    "evaluations",
    "results",
    "feedback",
}


def _build_engine() -> Engine:
    """Create a single shared SQLAlchemy engine with environment-appropriate pooling."""
    if _is_sqlite:
        eng = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return eng

    connect_args: Dict[str, Any] = {
        "connect_timeout": settings.db_connect_timeout_seconds,
    }
    if _is_postgres and "sslmode=" not in settings.database_url.lower():
        connect_args["sslmode"] = "require"

    return create_engine(
        settings.database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        future=True,
    )


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped SQLAlchemy session with safe rollback."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def transactional_session(bind_engine: Optional[Engine] = None) -> Generator[Session, None, None]:
    """Context manager for atomic multi-table operations with automatic commit/rollback."""
    factory = (
        sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=bind_engine)
        if bind_engine is not None
        else SessionLocal
    )
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_health(db: Optional[Session] = None) -> Dict[str, Any]:
    """Verify live database connectivity using ``SELECT 1`` without exposing secrets."""
    try:
        if db is not None:
            dialect = db.get_bind().dialect.name
            val = db.execute(text("SELECT 1")).scalar()
            info: Dict[str, Any] = {
                "connected": val == 1,
                "dialect": dialect,
            }
            if dialect == "postgresql":
                ver = db.execute(text("SELECT version()")).scalar()
                info["version"] = str(ver).split(",")[0] if ver else "unknown"
            return info

        with engine.connect() as conn:
            dialect = conn.dialect.name
            val = conn.execute(text("SELECT 1")).scalar()
            info = {
                "connected": val == 1,
                "dialect": dialect,
            }
            if dialect == "postgresql":
                ver = conn.execute(text("SELECT version()")).scalar()
                info["version"] = str(ver).split(",")[0] if ver else "unknown"
            return info
    except SQLAlchemyError as exc:
        logger.error("Database health check failed: %s", type(exc).__name__)
        return {
            "connected": False,
            "dialect": engine.dialect.name,
            "error": type(exc).__name__,
        }


def init_db() -> None:
    """Initialize database safely based on backend dialect.

    - PostgreSQL (Supabase): verifies connectivity and checks that schema tables
      managed by SQL/Alembic exist; never calls ``create_all()`` with legacy
      Phase 5 integer models against the UUID PostgreSQL schema.
    - SQLite (isolated fallback/tests): creates tables via ``Base.metadata.create_all``.
    """
    if _is_postgres:
        health = check_database_health()
        if not health.get("connected"):
            raise RuntimeError(
                f"Failed to connect to PostgreSQL database ({health.get('error', 'unknown')})."
            )
        present = set(inspect(engine).get_table_names(schema="public"))
        missing = sorted(EXPECTED_PG_TABLES - present)
        if missing:
            logger.warning(
                "PostgreSQL connected (%s), but missing expected tables: %s",
                health.get("version", "postgresql"),
                missing,
            )
        else:
            logger.info(
                "Supabase PostgreSQL ready (%s) — %d/10 schema tables verified.",
                health.get("version", "postgresql"),
                len(EXPECTED_PG_TABLES),
            )
        return

    from backend.models.pg_models import PgBase

    PgBase.metadata.create_all(bind=engine)
