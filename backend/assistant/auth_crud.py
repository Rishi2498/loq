"""CRUD operations for personal users (authentication).

Every operation is scoped by user id. Passwords are never stored
in plain text — only bcrypt hashes are persisted.
"""

from __future__ import annotations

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
