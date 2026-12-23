"""FastAPI application entry point for Phase 5 Backend.

Reuses existing:
- Phase 1 AI Evaluation Engine (`evaluation/`) via `backend/adapters/ai_engine_adapter.py`
- Phase 3 OCR System (`ocr/`) via `backend/adapters/ocr_adapter.py`
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import check_database_health, get_db, init_db
from backend.routes import auth, evaluation, exams, questions, results, uploads

settings = get_settings()

logging.basicConfig(
    level=logging.INFO if settings.debug else logging.WARNING,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Initializing database and upload directory...")
    init_db()
    _ = settings.resolved_upload_dir
    logger.info("%s ready (env=%s)", settings.app_name, settings.app_env)
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "Backend API integrating SQLAlchemy persistence, JWT authentication, "
        "secure answer sheet uploads, Phase 3 EasyOCR extraction, and Phase 1 "
        "rubric-based AI evaluation."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Restrict CORS to configured frontend origin(s) — never '*' with credentials
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred."},
    )


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Health check endpoint verifying live API and database connectivity."""
    db_status = check_database_health(db)
    is_ok = bool(db_status.get("connected"))
    return JSONResponse(
        status_code=200 if is_ok else 503,
        content={
            "status": "healthy" if is_ok else "degraded",
            "application": settings.app_name,
            "database": db_status,
        },
    )


# Register all API routers
app.include_router(auth.router)
app.include_router(exams.router)
app.include_router(questions.router)
app.include_router(uploads.router)
app.include_router(evaluation.router)
app.include_router(results.router)
