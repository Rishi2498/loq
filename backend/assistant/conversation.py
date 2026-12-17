"""Conversation session and message CRUD for the personal assistant.

All queries are filtered by ``user_id`` to enforce ownership boundaries.
"""

from __future__ import annotations

from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from assistant import models
from assistant.schemas import MessageCreate, SessionCreate


def create_session(db: Session, user_id: str, data: SessionCreate) -> models.ConversationSession:
    session = models.ConversationSession(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session(
    db: Session, user_id: str, session_id: str
) -> Optional[models.ConversationSession]:
    return (
        db.query(models.ConversationSession)
        .filter(
            models.ConversationSession.id == session_id,
            models.ConversationSession.user_id == user_id,
        )
        .first()
    )


def list_sessions(
    db: Session, user_id: str, limit: int = 50
) -> list[models.ConversationSession]:
    return (
        db.query(models.ConversationSession)
        .filter(models.ConversationSession.user_id == user_id)
        .order_by(models.ConversationSession.updated_at.desc())
        .limit(limit)
        .all()
    )


def delete_session(db: Session, user_id: str, session_id: str) -> bool:
    session = get_session(db, user_id, session_id)
    if session is None:
        return False
    db.delete(session)
    db.commit()
    return True


def add_message(
    db: Session,
    user_id: str,
    session_id: str,
    data: MessageCreate,
    commit: bool = True,
) -> models.ConversationMessage:
    """Append a message to an owned session.

    ``commit=False`` only flushes, so the caller can persist the message
    and related rows (e.g. a memory extraction job) in one transaction.
    """
    # Verify ownership of the session before appending.
    session = get_session(db, user_id, session_id)
    if session is None:
        raise ValueError("Session not found or not accessible")
    message = models.ConversationMessage(
        id=uuid4().hex,
        session_id=session_id,
        role=data.role,
        content=data.content,
    )
    db.add(message)
    session.updated_at = data.created_at if hasattr(data, "created_at") else None
    if not commit:
        db.flush()
        return message
    db.commit()
    db.refresh(message)
    return message


def get_messages(
    db: Session, user_id: str, session_id: str, limit: int = 100
) -> list[models.ConversationMessage]:
    session = get_session(db, user_id, session_id)
    if session is None:
        return []
    return (
        db.query(models.ConversationMessage)
        .filter(models.ConversationMessage.session_id == session_id)
        .order_by(models.ConversationMessage.created_at.asc())
        .limit(limit)
        .all()
    )
