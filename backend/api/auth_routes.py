"""Authentication routes: registration, login, and current-user profile.

Mounted under ``/auth``. Passwords are hashed with bcrypt and never
returned in responses. Access tokens are signed JWTs with expiration.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from assistant import auth
from assistant import auth_crud
from assistant.auth_schemas import (
    Token,
    TokenPayload,
    UserLogin,
    UserRegister,
    UserResponse,
)
from assistant.db import get_db
from assistant.security import current_authenticated_user, current_user_id
from config.settings import settings

router = APIRouter(tags=["Auth"])


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserRegister,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Register a new user account.

    The password is hashed with bcrypt before storage. Returns the
    public user representation (no password hash).
    """
    try:
        user = auth_crud.create_user(
            db,
            email=data.email,
            username=data.username,
            password=data.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=Token)
def login(
    data: UserLogin,
    db: Session = Depends(get_db),
) -> Token:
    """Authenticate a user and return a signed JWT access token.

    Validates username/password against the stored bcrypt hash.
    """
    user = auth_crud.authenticate_user(db, data.username, data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expires = timedelta(
        minutes=int(
            __import__("os").environ.get(
                "LOQAI_JWT_EXPIRY_MINUTES", "60"
            )
        )
    )
    token = auth.create_access_token(subject=user.id, expires_delta=expires)

    return Token(
        access_token=token,
        token_type="bearer",
        expires_in=int(expires.total_seconds()),
    )


# ---------------------------------------------------------------------------
# Current user profile
# ---------------------------------------------------------------------------

@router.get("/auth/me", response_model=UserResponse)
def get_current_user_profile(
    user_id: str = Depends(current_authenticated_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Return the profile of the currently authenticated user.

    Requires a valid JWT Bearer token regardless of AUTH_REQUIRED.
    """
    user = auth_crud.get_user(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# Dev-mode identity check (only available when AUTH_REQUIRED=false)
# ---------------------------------------------------------------------------

@router.get("/auth/whoami")
def whoami(
    user_id: str = Depends(current_user_id),
) -> dict:
    """Return the resolved user id for the current request.

    In development mode (AUTH_REQUIRED=false), this reflects the
    X-User-Id header or dev-user fallback. In production mode this
    endpoint returns 401 because current_user_id rejects unauthenticated
    requests.
    """
    return {"user_id": user_id}
