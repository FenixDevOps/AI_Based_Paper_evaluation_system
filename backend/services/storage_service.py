"""Private Supabase Storage service for student answer sheets.

Phase 6 – Step 8:
- Strictly backend-only: uses SUPABASE_SERVICE_ROLE_KEY from environment/.env.
- Never exposes the service-role key to React/frontend clients.
- Stores files inside a PRIVATE bucket (`answer-sheets`) using UUID-scoped paths
  (`exams/{exam_id}/students/{student_id}/{uuid}{ext}`).
- Reuses existing upload validation helpers from ``backend.utils.file_handler``.
- Provides temporary signed download URLs and a temp-file context manager so the
  existing Phase 3 OCR engine can process stored documents unchanged.
"""

from __future__ import annotations

import logging
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Optional, Tuple

from fastapi import HTTPException, UploadFile, status

from backend.config import get_settings
from backend.utils.file_handler import (
    ALLOWED_EXTENSIONS,
    ALLOWED_MIME_BY_EXT,
    _matches_magic_bytes,
    _sanitize_original_filename,
)

logger = logging.getLogger(__name__)

_cached_client: Any = None
_cached_client_key: Optional[Tuple[str, str]] = None


class StorageServiceError(RuntimeError):
    """Raised when Supabase Storage operations fail."""


def get_supabase_client() -> Any:
    """Return a cached backend-only Supabase client (service role)."""
    global _cached_client, _cached_client_key
    settings = get_settings()
    url = settings.supabase_url.strip()
    key = settings.supabase_service_role_key.strip()
    if not url or not key:
        raise StorageServiceError(
            "Supabase Storage is not configured (missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY)."
        )
    cache_key = (url, key)
    if _cached_client is not None and _cached_client_key == cache_key:
        return _cached_client

    from supabase import create_client

    _cached_client = create_client(url, key)
    _cached_client_key = cache_key
    return _cached_client


def _bucket_name() -> str:
    return get_settings().supabase_storage_bucket.strip() or "answer-sheets"


def ensure_private_bucket() -> dict:
    """Ensure the private answer-sheets bucket exists with strict MIME/size limits."""
    settings = get_settings()
    bucket = _bucket_name()
    client = get_supabase_client()

    existing = client.storage.list_buckets()
    for b in existing:
        b_name = b.name if hasattr(b, "name") else b.get("name")
        b_public = b.public if hasattr(b, "public") else b.get("public")
        if b_name == bucket:
            if b_public:
                client.storage.update_bucket(
                    bucket,
                    options={
                        "public": False,
                        "file_size_limit": settings.max_upload_size_bytes,
                        "allowed_mime_types": sorted(set(ALLOWED_MIME_BY_EXT.values())),
                    },
                )
                return {"name": bucket, "public": False, "action": "secured_existing"}
            return {"name": bucket, "public": False, "action": "already_private"}

    client.storage.create_bucket(
        bucket,
        options={
            "public": False,
            "file_size_limit": settings.max_upload_size_bytes,
            "allowed_mime_types": sorted(set(ALLOWED_MIME_BY_EXT.values())),
        },
    )
    return {"name": bucket, "public": False, "action": "created"}


def build_storage_path(exam_id: str, student_id: str, ext: str) -> Tuple[str, str]:
    """Generate a traversal-safe, unique storage path inside the bucket."""
    safe_ext = ext.lower()
    if safe_ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported extension '{safe_ext}'.")
    stored_filename = f"{uuid.uuid4().hex}{safe_ext}"
    # Validate UUID format so user-supplied path fragments can never traverse
    clean_exam = str(uuid.UUID(str(exam_id)))
    clean_student = str(uuid.UUID(str(student_id)))
    storage_path = f"exams/{clean_exam}/students/{clean_student}/{stored_filename}"
    return stored_filename, storage_path


def upload_answer_sheet_bytes(storage_path: str, content: bytes, mime_type: str) -> str:
    """Upload validated file bytes to the private Supabase Storage bucket."""
    bucket = _bucket_name()
    client = get_supabase_client()
    try:
        client.storage.from_(bucket).upload(
            path=storage_path,
            file=content,
            file_options={
                "content-type": mime_type,
                "upsert": "false",
            },
        )
        return storage_path
    except Exception as exc:
        logger.error("Supabase Storage upload failed: %s", type(exc).__name__)
        raise StorageServiceError(f"Failed to upload file to Supabase Storage: {exc}") from exc


async def validate_and_upload_to_supabase(
    file: UploadFile,
    *,
    exam_id: str,
    student_id: str,
) -> Tuple[str, str, str, int, str]:
    """Validate an UploadFile and persist it privately in Supabase Storage.

    Returns ``(original_name, stored_filename, storage_path, size_bytes, mime_type)``.
    """
    settings = get_settings()
    original_name = _sanitize_original_filename(file.filename or "")
    if not original_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename.",
        )

    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Allowed formats: PDF, JPG, JPEG, PNG.",
        )

    max_bytes = settings.max_upload_size_bytes
    content = await file.read(max_bytes + 1)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes).",
        )
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )
    if not _matches_magic_bytes(ext, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content does not match the declared '{ext}' format.",
        )

    mime_type = ALLOWED_MIME_BY_EXT[ext]
    stored_filename, storage_path = build_storage_path(exam_id, student_id, ext)
    try:
        upload_answer_sheet_bytes(storage_path, content, mime_type)
    except StorageServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Cloud storage upload failed. Please try again.",
        ) from exc

    return original_name, stored_filename, storage_path, len(content), mime_type


def download_answer_sheet_bytes(storage_path: str) -> bytes:
    """Download private answer sheet bytes from Supabase Storage."""
    bucket = _bucket_name()
    client = get_supabase_client()
    try:
        return client.storage.from_(bucket).download(storage_path)
    except Exception as exc:
        logger.error("Supabase Storage download failed: %s", type(exc).__name__)
        raise StorageServiceError(f"Failed to download file from Supabase Storage: {exc}") from exc


def create_signed_download_url(storage_path: str, expires_in: int = 300) -> str:
    """Create a short-lived signed URL for authorized backend-mediated viewing."""
    bucket = _bucket_name()
    client = get_supabase_client()
    try:
        resp = client.storage.from_(bucket).create_signed_url(storage_path, expires_in)
        signed = resp.get("signedURL") or resp.get("signedUrl")
        if not signed:
            raise StorageServiceError("Supabase did not return a signed URL.")
        return signed
    except StorageServiceError:
        raise
    except Exception as exc:
        raise StorageServiceError(f"Failed to generate signed URL: {exc}") from exc


def delete_answer_sheet(storage_path: str) -> None:
    """Delete an object from Supabase Storage (used for cleanup/rollbacks)."""
    bucket = _bucket_name()
    client = get_supabase_client()
    try:
        client.storage.from_(bucket).remove([storage_path])
    except Exception as exc:
        logger.warning("Supabase Storage delete failed: %s", type(exc).__name__)
        raise StorageServiceError(f"Failed to delete file from Supabase Storage: {exc}") from exc


@contextmanager
def local_temp_copy_for_ocr(storage_path: str) -> Generator[Path, None, None]:
    """Download a private Supabase Storage file to a temporary path for Phase 3 OCR."""
    suffix = Path(storage_path).suffix.lower() or ".pdf"
    content = download_answer_sheet_bytes(storage_path)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)
        yield tmp_path
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
