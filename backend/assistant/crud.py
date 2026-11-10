"""CRUD operations for personal tasks and notes.

Every operation is scoped by ``user_id`` to enforce ownership boundaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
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

