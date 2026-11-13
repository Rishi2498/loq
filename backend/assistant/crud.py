"""CRUD operations for personal tasks and notes.

Every operation is scoped by ``user_id`` to enforce ownership boundaries.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from assistant import models
from assistant.schemas import NoteCreate, NoteUpdate, TaskCreate, TaskUpdate


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

def create_task(db: Session, user_id: str, data: TaskCreate) -> models.PersonalTask:
    task = models.PersonalTask(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        description=data.description,
        due_at=data.due_at,
        status=data.status,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_task(db: Session, user_id: str, task_id: str) -> Optional[models.PersonalTask]:
    return (
        db.query(models.PersonalTask)
        .filter(models.PersonalTask.id == task_id, models.PersonalTask.user_id == user_id)
        .first()
    )


def list_tasks(
    db: Session, user_id: str, status: Optional[str] = None, limit: int = 100
) -> list[models.PersonalTask]:
    query = db.query(models.PersonalTask).filter(models.PersonalTask.user_id == user_id)
    if status:
        query = query.filter(models.PersonalTask.status == status)
    return query.order_by(models.PersonalTask.created_at.desc()).limit(limit).all()


def update_task(
    db: Session, user_id: str, task_id: str, data: TaskUpdate
) -> Optional[models.PersonalTask]:
    task = get_task(db, user_id, task_id)
    if task is None:
        return None
    if data.title is not None:
        task.title = data.title
    if data.description is not None:
        task.description = data.description
    if data.due_at is not None:
        task.due_at = data.due_at
    if data.status is not None:
        task.status = data.status
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: str, task_id: str) -> bool:
    task = get_task(db, user_id, task_id)
    if task is None:
        return False
    db.delete(task)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def create_note(db: Session, user_id: str, data: NoteCreate) -> models.PersonalNote:
    note = models.PersonalNote(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        content=data.content,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def get_note(db: Session, user_id: str, note_id: str) -> Optional[models.PersonalNote]:
    return (
        db.query(models.PersonalNote)
        .filter(models.PersonalNote.id == note_id, models.PersonalNote.user_id == user_id)
        .first()
    )


def list_notes(
    db: Session, user_id: str, limit: int = 100
) -> list[models.PersonalNote]:
    return (
        db.query(models.PersonalNote)
        .filter(models.PersonalNote.user_id == user_id)
        .order_by(models.PersonalNote.updated_at.desc())
        .limit(limit)
        .all()
    )


def update_note(
    db: Session, user_id: str, note_id: str, data: NoteUpdate
) -> Optional[models.PersonalNote]:
    note = get_note(db, user_id, note_id)
    if note is None:
        return None
    if data.title is not None:
        note.title = data.title
    if data.content is not None:
        note.content = data.content
    note.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user_id: str, note_id: str) -> bool:
    note = get_note(db, user_id, note_id)
    if note is None:
        return False
    db.delete(note)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Personal long-term memory
# ---------------------------------------------------------------------------

VALID_MEMORY_CATEGORIES = {
    "profile",
    "preferences",
    "projects",
    "goals",
    "instructions",
    "important_fact",
}


def create_memory(db: Session, user_id: str, data) -> models.PersonalMemory:
    category = data.category if data.category in VALID_MEMORY_CATEGORIES else "important_fact"
    memory = models.PersonalMemory(
        id=uuid4().hex,
        user_id=user_id,
        category=category,
        content=getattr(data, "content", "") or "",
        source_reference=getattr(data, "source_reference", None),
        importance_score=getattr(data, "importance_score", 5),
        confidence_score=getattr(data, "confidence_score", 5),
    )
    db.add(memory)
    db.commit()
    db.refresh(memory)
    return memory


def get_memory(db: Session, user_id: str, memory_id: str) -> Optional[models.PersonalMemory]:
    return (
        db.query(models.PersonalMemory)
        .filter(
            models.PersonalMemory.id == memory_id,
            models.PersonalMemory.user_id == user_id,
            models.PersonalMemory.is_deleted == 0,
        )
        .first()
    )


def list_memories(
    db: Session,
    user_id: str,
    category: Optional[str] = None,
    active_only: bool = True,
    limit: int = 100,
) -> list[models.PersonalMemory]:
    query = db.query(models.PersonalMemory).filter(
        models.PersonalMemory.user_id == user_id,
        models.PersonalMemory.is_deleted == 0,
    )
    if active_only:
        query = query.filter(models.PersonalMemory.is_active == 1)
    if category:
        query = query.filter(models.PersonalMemory.category == category)
    return (
        query.order_by(models.PersonalMemory.importance_score.desc(), models.PersonalMemory.updated_at.desc())
        .limit(limit)
        .all()
    )


def update_memory(
    db: Session, user_id: str, memory_id: str, data
) -> Optional[models.PersonalMemory]:
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return None
    if getattr(data, "category", None) is not None:
        memory.category = data.category if data.category in VALID_MEMORY_CATEGORIES else memory.category
    if getattr(data, "content", None) is not None:
        memory.content = data.content
    if getattr(data, "source_reference", None) is not None:
        memory.source_reference = data.source_reference
    if getattr(data, "importance_score", None) is not None:
        memory.importance_score = data.importance_score
    if getattr(data, "confidence_score", None) is not None:
        memory.confidence_score = data.confidence_score
    if getattr(data, "is_active", None) is not None:
        memory.is_active = 1 if data.is_active else 0
    memory.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(memory)
    return memory


def delete_memory(db: Session, user_id: str, memory_id: str) -> bool:
    """Soft-delete a memory: mark is_deleted=1 and is_active=0."""
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return False
    memory.is_deleted = 1
    memory.is_active = 0
    memory.updated_at = datetime.now(timezone.utc)
    db.commit()
    return True


def search_memories(
    db: Session,
    user_id: str,
    query: str,
    category: Optional[str] = None,
    limit: int = 10,
) -> list[models.PersonalMemory]:
    """Simple keyword-based search over memory content (owner-scoped).

    Uses case-insensitive LIKE matching on content. Results are ranked
    by importance score and recency, not semantic similarity.
    """
    like_pattern = f"%{query}%"
    q = db.query(models.PersonalMemory).filter(
        models.PersonalMemory.user_id == user_id,
        models.PersonalMemory.is_deleted == 0,
        models.PersonalMemory.is_active == 1,
        models.PersonalMemory.content.ilike(like_pattern),
    )
    if category:
        q = q.filter(models.PersonalMemory.category == category)
    return q.order_by(
        models.PersonalMemory.importance_score.desc(),
        models.PersonalMemory.updated_at.desc(),
    ).limit(limit).all()


def record_memory_access(db: Session, user_id: str, memory_id: str) -> bool:
    """Update last_accessed_at for a memory (owner-scoped)."""
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return False
    memory.last_accessed_at = datetime.now(timezone.utc)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------

def create_reminder(db: Session, user_id: str, data) -> models.PersonalReminder:
    reminder = models.PersonalReminder(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        due_at=data.due_at,
        timezone=data.timezone,
        related_task_id=data.related_task_id,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


def get_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    return (
        db.query(models.PersonalReminder)
        .filter(
            models.PersonalReminder.id == reminder_id,
            models.PersonalReminder.user_id == user_id,
        )
        .first()
    )


def list_reminders(
    db: Session, user_id: str, status: Optional[str] = None, limit: int = 100
) -> list[models.PersonalReminder]:
    query = db.query(models.PersonalReminder).filter(
        models.PersonalReminder.user_id == user_id
    )
    if status:
        query = query.filter(models.PersonalReminder.status == status)
    return query.order_by(models.PersonalReminder.due_at.asc()).limit(limit).all()


def complete_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    reminder.status = "completed"
    reminder.completed_at = datetime.now(timezone.utc)
    reminder.updated_at = reminder.completed_at
    db.commit()
    db.refresh(reminder)
    return reminder


def snooze_reminder(
    db: Session, user_id: str, reminder_id: str, minutes: int
) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    now = datetime.now(timezone.utc)
    reminder.status = "snoozed"
    reminder.due_at = now + timedelta(minutes=minutes)
    # New due cycle: the old notification must not suppress the new one.
    reminder.last_notified_at = None
    reminder.updated_at = now
    db.commit()
    db.refresh(reminder)
    return reminder


def cancel_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    reminder.status = "cancelled"
    reminder.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(reminder)
    return reminder


# ---------------------------------------------------------------------------
# In-app notifications
# ---------------------------------------------------------------------------

def create_notification(
    db: Session,
    user_id: str,
    *,
    title: str,
    body: str = "",
    type: str = "reminder_due",
    reminder_id: Optional[str] = None,
    due_at: Optional[datetime] = None,
) -> Optional[models.Notification]:
    """Insert one notification row.

    Returns ``None`` (no error) when the (reminder_id, due_at) cycle was
    already delivered — the unique constraint guarantees duplicates are
    impossible even across restarts and concurrent scheduler workers.
    """
    existing = None
    if reminder_id is not None:
        existing = (
            db.query(models.Notification)
            .filter(
                models.Notification.reminder_id == reminder_id,
                models.Notification.due_at == due_at,
            )
            .first()
        )
    if existing is not None:
        return None
    notification = models.Notification(
        id=uuid4().hex,
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        reminder_id=reminder_id,
        due_at=due_at,
    )
    db.add(notification)
    return notification


def list_notifications(
    db: Session, user_id: str, unread_only: bool = False, limit: int = 50
) -> list[models.Notification]:
    query = db.query(models.Notification).filter(
        models.Notification.user_id == user_id
    )
    if unread_only:
        query = query.filter(models.Notification.read_at.is_(None))
    return query.order_by(models.Notification.created_at.desc()).limit(limit).all()


def mark_notification_read(
    db: Session, user_id: str, notification_id: str
) -> Optional[models.Notification]:
    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == notification_id,
            models.Notification.user_id == user_id,
        )
        .first()
    )
    if notification is None:
        return None
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification


