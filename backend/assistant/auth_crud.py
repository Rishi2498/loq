"""CRUD operations for personal users (authentication).

Every operation is scoped by user id. Passwords are never stored
in plain text — only bcrypt hashes are persisted.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from assistant import auth
from assistant import models


def create_user(
    db: Session,
    *,
    email: str,
    username: str,
    password: str,
) -> models.PersonalUser:
    """Create a new user with a hashed password.

    Raises ``ValueError`` if email or username already exists.
    """
    existing_email = (
        db.query(models.PersonalUser)
        .filter(models.PersonalUser.email == email)
        .first()
    )
    if existing_email is not None:
        raise ValueError("A user with that email already exists.")

    existing_username = (
        db.query(models.PersonalUser)
        .filter(models.PersonalUser.username == username)
        .first()
    )
    if existing_username is not None:
        raise ValueError("A user with that username already exists.")

    user = models.PersonalUser(
        email=email,
        username=username,
        password_hash=auth.hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_user_by_username(db: Session, username: str) -> Optional[models.PersonalUser]:
    """Return the user with ``username`` or ``None`` when not found."""
    return (
        db.query(models.PersonalUser)
        .filter(models.PersonalUser.username == username)
        .first()
    )


def get_user_by_email(db: Session, email: str) -> Optional[models.PersonalUser]:
    """Return the user with ``email`` or ``None`` when not found."""
    return (
        db.query(models.PersonalUser)
        .filter(models.PersonalUser.email == email)
        .first()
    )


def get_user(db: Session, user_id: str) -> Optional[models.PersonalUser]:
    """Return the user with ``user_id`` or ``None`` when not found."""
    return (
        db.query(models.PersonalUser)
        .filter(models.PersonalUser.id == user_id)
        .first()
    )


def authenticate_user(
    db: Session, username: str, password: str
) -> Optional[models.PersonalUser]:
    """Validate credentials and return the user, or ``None`` on failure."""
    user = get_user_by_username(db, username)
    if user is None:
        return None
    if user.is_active != 1:
        return None
    if not auth.verify_password(password, user.password_hash):
        return None
    return user


# ---------------------------------------------------------------------------
# Refresh tokens
# ---------------------------------------------------------------------------

def _hash_token(token: str) -> str:
    """Hash a plaintext token for storage."""
    import hashlib

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_refresh_token(
    db: Session,
    *,
    user_id: str,
    plain_token: str,
    expires_delta: timedelta,
) -> models.RefreshToken:
    """Create and store a refresh token.

    Returns the ORM row. The plaintext token is returned separately by
    the caller (only once).
    """
    token_hash = _hash_token(plain_token)
    expires_at = datetime.now(timezone.utc) + expires_delta
    row = models.RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_refresh_token_by_hash(
    db: Session, token_hash: str
) -> Optional[models.RefreshToken]:
    """Return the refresh token row matching ``token_hash``."""
    return (
        db.query(models.RefreshToken)
        .filter(models.RefreshToken.token_hash == token_hash)
        .first()
    )


def revoke_refresh_token(
    db: Session, row: models.RefreshToken
) -> None:
    """Mark a refresh token as revoked."""
    row.revoked_at = datetime.now(timezone.utc)
    db.commit()


def revoke_all_refresh_tokens_for_user(
    db: Session, user_id: str
) -> int:
    """Revoke all non-revoked refresh tokens for a user.

    Returns the number of tokens revoked.
    """
    rows = (
        db.query(models.RefreshToken)
        .filter(
            models.RefreshToken.user_id == user_id,
            models.RefreshToken.revoked_at.is_(None),
        )
        .all()
    )
    now = datetime.now(timezone.utc)
    for row in rows:
        row.revoked_at = now
    db.commit()
    return len(rows)


def cleanup_expired_refresh_tokens(db: Session) -> int:
    """Delete expired refresh tokens. Returns the number deleted."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(models.RefreshToken)
        .filter(models.RefreshToken.expires_at < now)
        .all()
    )
    count = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    return count


# ---------------------------------------------------------------------------
# User tokens (email verification / password reset)
# ---------------------------------------------------------------------------

def create_user_token(
    db: Session,
    *,
    user_id: str,
    plain_token: str,
    token_type: str,
    expires_delta: timedelta,
) -> models.UserToken:
    """Create a short-lived user token (email verification or password
    reset). Any existing unused token of the same type for the user is
    marked as used first.
    """
    token_hash = _hash_token(plain_token)
    expires_at = datetime.now(timezone.utc) + expires_delta

    # Invalidate any existing unused token of the same type.
    existing = (
        db.query(models.UserToken)
        .filter(
            models.UserToken.user_id == user_id,
            models.UserToken.token_type == token_type,
            models.UserToken.used_at.is_(None),
        )
        .all()
    )
    now = datetime.now(timezone.utc)
    for row in existing:
        row.used_at = now

    row = models.UserToken(
        user_id=user_id,
        token_hash=token_hash,
        token_type=token_type,
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_user_token_by_hash(
    db: Session, token_hash: str
) -> Optional[models.UserToken]:
    """Return the user token row matching ``token_hash``."""
    return (
        db.query(models.UserToken)
        .filter(models.UserToken.token_hash == token_hash)
        .first()
    )


def mark_user_token_used(
    db: Session, row: models.UserToken
) -> None:
    """Mark a user token as used."""
    row.used_at = datetime.now(timezone.utc)
    db.commit()


def cleanup_expired_user_tokens(db: Session) -> int:
    """Delete expired user tokens. Returns the number deleted."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(models.UserToken)
        .filter(models.UserToken.expires_at < now)
        .all()
    )
    count = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    return count
