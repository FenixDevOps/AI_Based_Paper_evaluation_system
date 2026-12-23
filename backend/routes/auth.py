"""Authentication and profile routes (UUID-ready)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.pg_models import PgUser
from backend.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)
from backend.services.auth_service import (
    authenticate_user,
    register_user,
    update_user_profile,
)
from backend.utils.security import get_current_user

router = APIRouter(tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Register a new teacher or student account with bcrypt-hashed password."""
    return register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user credentials and issue a signed JWT access token."""
    return authenticate_user(db, payload)


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: PgUser = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile (never exposes password hash)."""
    return UserResponse.model_validate(current_user)


@router.put("/profile", response_model=UserResponse)
def edit_profile(
    payload: UpdateProfileRequest,
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update authenticated user's full name, email, or institution."""
    updated = update_user_profile(db, current_user, payload)
    return UserResponse.model_validate(updated)
