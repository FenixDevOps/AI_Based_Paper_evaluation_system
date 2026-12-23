"""Secure multipart upload validation and storage helpers.

Enforces extension allow-list, magic-byte content checks, non-empty size,
configurable maximum size, UUID filenames, and strict path-traversal defense.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status

from backend.config import get_settings

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def _sanitize_original_filename(filename: str) -> str:
    """Strip any directory components from an uploaded filename."""
    return Path(filename or "").name.replace("\x00", "").strip()


def _matches_magic_bytes(ext: str, content: bytes) -> bool:
    """Verify actual binary file header matches the declared extension."""
    if ext == ".pdf":
        return content.startswith(b"%PDF-")
    if ext in (".jpg", ".jpeg"):
        return content.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    return False


async def save_validated_upload(file: UploadFile) -> Tuple[str, str, Path, int, str]:
    """Validate and save an uploaded answer sheet inside the controlled upload directory.

    Returns ``(safe_original_name, stored_filename, absolute_path, size_bytes, mime_type)``.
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
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )

    if not _matches_magic_bytes(ext, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content does not match the declared '{ext}' format.",
        )

    upload_dir = settings.resolved_upload_dir.resolve()
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    destination = (upload_dir / stored_filename).resolve()

    # Defense-in-depth path traversal check
    if upload_dir not in destination.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload destination path.",
        )

    destination.write_bytes(content)
    mime_type = ALLOWED_MIME_BY_EXT[ext]
    return original_name, stored_filename, destination, len(content), mime_type
