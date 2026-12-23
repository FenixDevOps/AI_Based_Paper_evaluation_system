"""Centralized Pydantic settings configuration for the FastAPI backend."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Ephemeral per-process fallback used ONLY if JWT_SECRET_KEY is not configured in env/.env
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Environment-driven application configuration."""

    app_name: str = "AI Answer Sheet Evaluation System"
    app_env: str = "development"
    debug: bool = True

    # Supabase Configuration (credentials loaded strictly from environment / .env)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "answer-sheets"

    # Database: SQLite fallback locally; Supabase PostgreSQL via DATABASE_URL env var
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'gradelens.db').as_posix()}"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: int = 30
    db_pool_recycle_seconds: int = 1800
    db_connect_timeout_seconds: int = 10

    # JWT Security
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720

    # CORS
    frontend_url: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # File uploads
    upload_dir: str = str(BACKEND_DIR / "uploads")
    max_upload_size_mb: int = 15

    # Existing Phase 1 & Phase 3 settings
    ai_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    ocr_languages: str = "en"
    ocr_pdf_dpi: int = 200

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(PROJECT_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def effective_jwt_secret(self) -> str:
        """Return configured secret or an ephemeral dev-only random key."""
        key = self.jwt_secret_key.strip()
        if key and key != "replace-with-strong-random-secret-key":
            return key
        if self.app_env.lower() == "production":
            raise RuntimeError(
                "JWT_SECRET_KEY must be configured in environment variables for production."
            )
        logger.warning(
            "JWT_SECRET_KEY is not set; using ephemeral development key "
            "(tokens reset on server restart)."
        )
        return _EPHEMERAL_DEV_SECRET

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        if self.frontend_url.strip():
            fe = self.frontend_url.strip().rstrip("/")
            if fe not in origins:
                origins.append(fe)
        return origins

    @property
    def ocr_language_list(self) -> List[str]:
        return [lang.strip().lower() for lang in self.ocr_languages.split(",") if lang.strip()]

    @property
    def resolved_upload_dir(self) -> Path:
        p = Path(self.upload_dir)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql://", "postgresql+"))

    @property
    def has_supabase_config(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def max_upload_size_bytes(self) -> int:
        return int(self.max_upload_size_mb) * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
