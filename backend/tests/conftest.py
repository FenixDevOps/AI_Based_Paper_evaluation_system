"""Shared pytest fixtures providing an isolated 10-table UUID SQLite DB and temp upload dir."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Ensure test JWT secret is set before importing backend app
os.environ.setdefault("JWT_SECRET_KEY", "test-only-ephemeral-secret-for-pytest-suite-123456")

import backend.main as backend_main
import backend.services.upload_service as upload_svc
from backend.config import get_settings
from backend.database import get_db
from backend.models.pg_models import PgBase


@pytest.fixture()
def test_engine(tmp_path: Path):
    db_file = tmp_path / "test_gradelens.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    PgBase.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def client(
    tmp_path: Path,
    test_engine,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    # Keep unit tests strictly isolated from live Supabase PostgreSQL / Storage
    monkeypatch.setattr(upload_svc, "use_supabase_storage", lambda: False)
    monkeypatch.setattr(backend_main, "init_db", lambda: None)

    TestSession = sessionmaker(
        autocommit=False, autoflush=False, expire_on_commit=False, bind=test_engine
    )

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestSession()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    backend_main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(backend_main.app) as tc:
        yield tc
    backend_main.app.dependency_overrides.clear()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_and_token(
    client: TestClient,
    *,
    full_name: str,
    email: str,
    password: str = "StrongPass@123",
    role: str = "teacher",
    institution: str = "CSE College",
) -> tuple[str, dict]:
    resp = client.post(
        "/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "role": role,
            "institution": institution,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], data["user"]
