"""Authentication and user profile service layer (Supabase PostgreSQL UUID)."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models.pg_models import PgUser
from backend.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)
from backend.utils.security import create_access_token, hash_password, verify_password
from backend.utils.validators import validate_email_address, validate_role


def register_user(db: Session, payload: RegisterRequest) -> TokenResponse:
    try:
        email = validate_email_address(payload.email)
        role = validate_role(payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing = db.scalar(select(PgUser).where(PgUser.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    identifier = (payload.identifier or "").strip()
    if not identifier:
        prefix = "FAC" if role == "teacher" else "STU"
        count = int(db.scalar(select(func.count(PgUser.id)).where(PgUser.role == role)) or 0) + 1
        identifier = f"{prefix}-{count:03d}"

    user = PgUser(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=role,
        institution=payload.institution.strip(),
        identifier=identifier,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(user_id=user.id, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


def authenticate_user(db: Session, payload: LoginRequest) -> TokenResponse:
    try:
        email = validate_email_address(payload.email)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc

    user = db.scalar(select(PgUser).where(PgUser.email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    settings = get_settings()
    token = create_access_token(user_id=user.id, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


def update_user_profile(db: Session, user: PgUser, payload: UpdateProfileRequest) -> PgUser:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.institution is not None:
        user.institution = payload.institution.strip()
    if payload.email is not None:
        try:
            new_email = validate_email_address(payload.email)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        if new_email != user.email:
            clash = db.scalar(select(PgUser).where(PgUser.email == new_email))
            if clash is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That email address is already registered to another account.",
                )
            user.email = new_email

    db.commit()
    db.refresh(user)
    return user
