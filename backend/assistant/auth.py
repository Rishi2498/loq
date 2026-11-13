"""Authentication helpers: password hashing and JWT token management.

Uses bcrypt for password hashing and PyJWT for signed, expiring access
tokens. All secrets (JWT secret key) come from environment variables.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

from config.settings import settings


#: Algorithm used for JWT signatures.
_JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Hash ``password`` with bcrypt and return the encoded hash string."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return ``True`` if ``plain_password`` matches ``hashed_password``."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def _jwt_secret() -> str:
    """Return the JWT signing secret from the environment.

    Raises ``RuntimeError`` when the secret is missing or insecure so the
    application fails loudly rather than signing tokens with a weak key.
    """
    secret = os.environ.get("LOQAI_JWT_SECRET", "")
    if not secret:
        raise RuntimeError(
            "LOQAI_JWT_SECRET environment variable is required for "
            "authentication. Set it to a strong random value."
        )
    if len(secret) < 16:
        raise RuntimeError(
            "LOQAI_JWT_SECRET must be at least 16 characters long."
        )
    return secret


def _token_expiry_minutes() -> int:
    """Return the access token expiry in minutes from configuration."""
    return int(
        os.environ.get("LOQAI_JWT_EXPIRY_MINUTES", "60")
    )


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token for ``subject`` (user id)."""
    now = datetime.now(timezone.utc)
    if expires_delta is not None:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=_token_expiry_minutes())

    payload = {
        "sub": subject,
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=_JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    """Validate and decode a JWT access token.

    Returns the payload dict on success, or ``None`` when the token is
    malformed, expired, or signed with an invalid signature.
    """
    try:
        payload = jwt.decode(
            token, _jwt_secret(), algorithms=[_JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

    # Defensive: ensure required claims are present.
    if "sub" not in payload or "exp" not in payload:
        return None
    return payload


def create_token_pair(
    subject: str,
    access_expires_delta: Optional[timedelta] = None,
    refresh_expires_delta: Optional[timedelta] = None,
) -> tuple[str, str]:
    """Create an access token and a refresh token for ``subject``.

    Returns ``(access_token, refresh_token)`` as plaintext strings.
    The refresh token plaintext is only returned once.
    """
    access_token = create_access_token(
        subject, expires_delta=access_expires_delta
    )
    if refresh_expires_delta is None:
        refresh_expires_delta = timedelta(
            days=int(
                os.environ.get("LOQAI_REFRESH_TOKEN_EXPIRY_DAYS", "7")
            )
        )
    import secrets

    refresh_token = secrets.token_urlsafe(32)
    return access_token, refresh_token
