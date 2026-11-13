"""Pydantic schemas for authentication requests/responses.

Schemas intentionally do not expose password hashes. All write schemas
omit server-resolved values (user id, timestamps).
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class UserRegister(BaseModel):
    """Request schema for user registration."""

    email: str = Field(
        ...,
        min_length=3,
        max_length=254,
        description="User email address.",
    )
    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        description="Unique username.",
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Account password (hashed server-side).",
    )


class UserLogin(BaseModel):
    """Request schema for user login."""

    username: str = Field(..., description="Username.")
    password: str = Field(..., description="Account password.")


class Token(BaseModel):
    """Access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenPair(BaseModel):
    """Access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""

    refresh_token: str


class LogoutResponse(BaseModel):
    """Logout response."""

    status: str


class PasswordResetRequest(BaseModel):
    """Request schema for password reset initiation."""

    email: str = Field(..., description="User email address.")


class PasswordResetConfirm(BaseModel):
    """Request schema for password reset confirmation."""

    token: str = Field(..., description="Password reset token.")
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="New password.",
    )


class EmailVerificationRequest(BaseModel):
    """Request schema for email verification (resend)."""

    email: str = Field(..., description="User email address.")


class UserResponse(BaseModel):
    """Public user representation (no password hash)."""

    id: str
    email: str
    username: str
    is_active: bool
    is_superuser: bool
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @property
    def authenticated(self) -> bool:
        return self.is_active == 1


class TokenPayload(BaseModel):
    """Decoded JWT payload claims."""

    sub: str
    exp: int
    iat: int
    type: str = "access"
