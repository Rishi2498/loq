"""Authentication routes: registration, login, refresh, logout,
password reset, and email verification.

Mounted under ``/auth``. Passwords are hashed with bcrypt and never
returned in responses. Access tokens are signed JWTs with expiration.
Refresh tokens are stored server-side and rotated on use.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from assistant import auth
from assistant import auth_crud
from assistant import auth_email
from assistant.auth_rate_limit import rate_limiter
from assistant.auth_schemas import (
    EmailVerificationRequest,
    LogoutResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshTokenRequest,
    Token,
    TokenPair,
    UserLogin,
    UserRegister,
    UserResponse,
)
from assistant.db import get_db
from assistant.security import current_authenticated_user, current_user_id
from config.settings import settings

router = APIRouter(tags=["Auth"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _client_identifier(request: Request) -> str:
    """Return a rate-limit identifier for the request.

    Uses the client host (or forwarded host) so that different clients
    are rate-limited independently.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    client = request.client
    return client.host if client else "unknown"


def _check_rate_limit(request: Request) -> None:
    """Enforce rate limiting on auth endpoints when enabled.

    Raises ``HTTPException`` (429) when the limit is exceeded.
    Disabled in test mode to avoid cross-test rate limit interference.
    """
    if not settings.RATE_LIMIT_AUTH_ENDPOINTS or settings.TEST_MODE:
        return
    identifier = _client_identifier(request)
    allowed, remaining, reset_at = rate_limiter.check(identifier)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={
                "Retry-After": str(int(reset_at - time.time())),
                "X-RateLimit-Remaining": "0",
            },
        )


import time  # noqa: E402  (needed by _check_rate_limit)


def _create_token_pair_for_user(
    user_id: str,
) -> TokenPair:
    """Create an access + refresh token pair for a user.

    The refresh token is stored server-side (hashed) and the plaintext
    is returned to the client once.
    """
    access_expires = timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRY_MINUTES
    )
    refresh_expires = timedelta(
        days=settings.REFRESH_TOKEN_EXPIRY_DAYS
    )
    access_token, refresh_plain = auth.create_token_pair(
        subject=user_id,
        access_expires_delta=access_expires,
        refresh_expires_delta=refresh_expires,
    )

    db = next(get_db())
    try:
        auth_crud.create_refresh_token(
            db,
            user_id=user_id,
            plain_token=refresh_plain,
            expires_delta=refresh_expires,
        )
    finally:
        db.close()

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_plain,
        token_type="bearer",
        expires_in=int(access_expires.total_seconds()),
    )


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
    request: Request,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Register a new user account.

    The password is hashed with bcrypt before storage. An email
    verification token is created and a verification email is sent
    (or logged when SMTP is not configured).
    """
    _check_rate_limit(request)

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

    # Create email verification token and send verification email.
    import secrets

    verify_plain = secrets.token_urlsafe(32)
    verify_expires = timedelta(
        minutes=settings.EMAIL_VERIFICATION_EXPIRY_MINUTES
    )
    auth_crud.create_user_token(
        db,
        user_id=user.id,
        plain_token=verify_plain,
        token_type="email_verification",
        expires_delta=verify_expires,
    )

    # Build verification URL (best-effort; frontend base URL from env).
    frontend_base = os.environ.get(
        "LOQAI_FRONTEND_BASE_URL", "http://localhost:5173"
    )
    verification_url = (
        f"{frontend_base}/verify-email?token={verify_plain}"
    )
    subject, body_text, body_html = auth_email.build_verification_email(
        user.email, user.username, verification_url
    )
    auth_email.send_email(user.email, subject, body_text, body_html)

    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=TokenPair)
def login(
    data: UserLogin,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenPair:
    """Authenticate a user and return an access + refresh token pair.

    Validates username/password against the stored bcrypt hash.
    The refresh token is stored server-side for rotation.
    """
    _check_rate_limit(request)

    user = auth_crud.authenticate_user(db, data.username, data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return _create_token_pair_for_user(user.id)


# ---------------------------------------------------------------------------
# Refresh token rotation
# ---------------------------------------------------------------------------

@router.post("/auth/refresh", response_model=TokenPair)
def refresh(
    data: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenPair:
    """Rotate a refresh token.

    The presented refresh token is validated (hash match, not revoked,
    not expired). If valid, it is revoked and a new access + refresh
    token pair is issued. The old token's replacement is recorded for
    replay detection.
    """
    _check_rate_limit(request)

    token_hash = auth_crud._hash_token(data.refresh_token)
    row = auth_crud.get_refresh_token_by_hash(db, token_hash)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    if row.revoked_at is not None:
        # Token already used/revoked — possible replay attack.
        # Revoke all tokens for this user as a safety measure.
        auth_crud.revoke_all_refresh_tokens_for_user(db, row.user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if row.expires_at < now_naive:
        auth_crud.revoke_refresh_token(db, row)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Rotate: revoke old, issue new.
    auth_crud.revoke_refresh_token(db, row)
    return _create_token_pair_for_user(row.user_id)


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@router.post("/auth/logout", response_model=LogoutResponse)
def logout(
    user_id: str = Depends(current_authenticated_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    """Revoke all refresh tokens for the current user.

    Requires a valid JWT Bearer token.
    """
    auth_crud.revoke_all_refresh_tokens_for_user(db, user_id)
    return LogoutResponse(status="revoked")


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
# Password reset
# ---------------------------------------------------------------------------

@router.post("/auth/password-reset-request", status_code=status.HTTP_202_ACCEPTED)
def password_reset_request(
    data: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Request a password reset.

    Always returns 202 regardless of whether the email exists, to avoid
    enumerating users. If the email exists, a password reset token is
    created and a reset email is sent (or logged when SMTP is not
    configured).
    """
    _check_rate_limit(request)

    user = auth_crud.get_user_by_email(db, data.email)
    if user is not None:
        import secrets

        reset_plain = secrets.token_urlsafe(32)
        reset_expires = timedelta(
            minutes=settings.PASSWORD_RESET_EXPIRY_MINUTES
        )
        auth_crud.create_user_token(
            db,
            user_id=user.id,
            plain_token=reset_plain,
            token_type="password_reset",
            expires_delta=reset_expires,
        )

        frontend_base = os.environ.get(
            "LOQAI_FRONTEND_BASE_URL", "http://localhost:5173"
        )
        reset_url = f"{frontend_base}/reset-password?token={reset_plain}"
        subject, body_text, body_html = auth_email.build_password_reset_email(
            user.email, user.username, reset_url
        )
        auth_email.send_email(user.email, subject, body_text, body_html)

    return {"accepted": True}


@router.post("/auth/password-reset-confirm", status_code=status.HTTP_200_OK)
def password_reset_confirm(
    data: PasswordResetConfirm,
    db: Session = Depends(get_db),
) -> dict:
    """Confirm a password reset using a valid token.

    Validates the token (hash match, not used, not expired), marks it
    used, and updates the user's password.
    """
    token_hash = auth_crud._hash_token(data.token)
    row = auth_crud.get_user_token_by_hash(db, token_hash)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid password reset token.",
        )

    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    if row.token_type != "password_reset":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token type.",
        )
    if row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has already been used.",
        )
    if row.expires_at < now_naive:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user = auth_crud.get_user(db, row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User not found.",
        )

    # Update password and mark token used.
    user.password_hash = auth.hash_password(data.new_password)
    auth_crud.mark_user_token_used(db, row)
    db.commit()

    return {"status": "password_reset"}


# ---------------------------------------------------------------------------
# Email verification
# ---------------------------------------------------------------------------

@router.post("/auth/email-verification-request", status_code=status.HTTP_202_ACCEPTED)
def email_verification_request(
    data: EmailVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Request email verification (resend verification email).

    Always returns 202 regardless of whether the email exists, to avoid
    enumerating users.
    """
    _check_rate_limit(request)

    user = auth_crud.get_user_by_email(db, data.email)
    if user is not None:
        import secrets

        verify_plain = secrets.token_urlsafe(32)
        verify_expires = timedelta(
            minutes=settings.EMAIL_VERIFICATION_EXPIRY_MINUTES
        )
        auth_crud.create_user_token(
            db,
            user_id=user.id,
            plain_token=verify_plain,
            token_type="email_verification",
            expires_delta=verify_expires,
        )

        frontend_base = os.environ.get(
            "LOQAI_FRONTEND_BASE_URL", "http://localhost:5173"
        )
        verification_url = (
            f"{frontend_base}/verify-email?token={verify_plain}"
        )
        subject, body_text, body_html = auth_email.build_verification_email(
            user.email, user.username, verification_url
        )
        auth_email.send_email(user.email, subject, body_text, body_html)

    return {"accepted": True}


@router.get("/auth/verify-email", status_code=status.HTTP_200_OK)
def verify_email(
    token: str,
    db: Session = Depends(get_db),
) -> dict:
    """Verify a user's email address using a verification token.

    Validates the token (hash match, not used, not expired), marks it
    used, and marks the user's email as verified.
    """
    token_hash = auth_crud._hash_token(token)
    row = auth_crud.get_user_token_by_hash(db, token_hash)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email verification token.",
        )

    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    if row.token_type != "email_verification":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token type.",
        )
    if row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email verification token has already been used.",
        )
    if row.expires_at < now_naive:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email verification token has expired.",
        )

    user = auth_crud.get_user(db, row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User not found.",
        )

    # Mark token used. Email verification status is implicit — a used
    # email_verification token means the email was verified.
    auth_crud.mark_user_token_used(db, row)
    db.commit()

    return {"status": "email_verified"}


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
