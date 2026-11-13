"""Typed personal reminder tools.

Mirrors ``task_tools.py``: all functions receive ``user_id`` (resolved
server-side from the trusted header) and operate only on the caller's
own reminders. ``due_at`` must already be an ISO-8601 timestamp —
natural-language dates are resolved by the planner before a tool runs,
and ``assistant.timeparse.resolve_due_at`` rejects past or unparseable
times so the scheduler only ever sees a validated timestamp.
"""

from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from assistant import crud
from assistant.db import get_db
from assistant.timeparse import resolve_due_at
from config.settings import settings


# -----------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------

class ReminderCreateInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    due_at: str = Field(..., min_length=1, max_length=64,
                        description="ISO-8601 date and time, e.g. 2026-11-13T10:00:00+05:30")
    timezone: Optional[str] = Field(default=None, max_length=64)
    related_task_id: Optional[str] = None

    @model_validator(mode="after")
    def _validate_due_at(self):
        tz_name = self.timezone or settings.ASSISTANT_DEFAULT_TIMEZONE
        due_utc = resolve_due_at(self.due_at, tz_name)
        self.due_at = due_utc.isoformat()
        self.timezone = tz_name
        return self


class ReminderListInput(BaseModel):
    status: Optional[str] = Field(default=None, max_length=20)
    limit: int = Field(default=100, ge=1, le=500)


class ReminderGetInput(BaseModel):
    reminder_id: str


class ReminderActionInput(BaseModel):
    reminder_id: str


class ReminderSnoozeInput(BaseModel):
    reminder_id: str
    minutes: int = Field(..., ge=1, le=10080)


# -----------------------------------------------------------------------
# Tool functions (receive user_id server-side)
# -----------------------------------------------------------------------

def reminder_create(*, user_id: str, title: str, due_at: str,
                    timezone: Optional[str] = None,
                    related_task_id: Optional[str] = None) -> dict:
    tz_name = timezone or settings.ASSISTANT_DEFAULT_TIMEZONE
    due_utc = resolve_due_at(due_at, tz_name)
    db = next(get_db())
    try:
        reminder = crud.create_reminder(
            db, user_id,
            type("RC", (), {
                "title": title,
                "due_at": due_utc,
                "timezone": tz_name,
                "related_task_id": related_task_id,
            })(),
        )
        return {
            "id": reminder.id,
            "title": reminder.title,
            "due_at": reminder.due_at.isoformat(),
            "timezone": reminder.timezone,
            "status": reminder.status,
        }
    finally:
        db.close()


def reminder_list(*, user_id: str, status: Optional[str] = None, limit: int = 100) -> dict:
    db = next(get_db())
    try:
        reminders = crud.list_reminders(db, user_id, status=status, limit=limit)
        return {
            "reminders": [
                {
                    "id": r.id,
                    "title": r.title,
                    "due_at": r.due_at.isoformat(),
                    "timezone": r.timezone,
                    "status": r.status,
                }
                for r in reminders
            ]
        }
    finally:
        db.close()


def reminder_get(*, user_id: str, reminder_id: str) -> dict:
    db = next(get_db())
    try:
        reminder = crud.get_reminder(db, user_id, reminder_id)
        if reminder is None:
            return {"error": "reminder not found"}
        return {
            "id": reminder.id,
            "title": reminder.title,
            "due_at": reminder.due_at.isoformat(),
            "timezone": reminder.timezone,
            "status": reminder.status,
            "related_task_id": reminder.related_task_id,
        }
    finally:
        db.close()


def reminder_complete(*, user_id: str, reminder_id: str) -> dict:
    db = next(get_db())
    try:
        reminder = crud.complete_reminder(db, user_id, reminder_id)
        if reminder is None:
            return {"error": "reminder not found"}
        return {"id": reminder.id, "status": reminder.status}
    finally:
        db.close()


def reminder_snooze(*, user_id: str, reminder_id: str, minutes: int) -> dict:
    db = next(get_db())
    try:
        reminder = crud.snooze_reminder(db, user_id, reminder_id, minutes)
        if reminder is None:
            return {"error": "reminder not found"}
        return {
            "id": reminder.id,
            "status": reminder.status,
            "due_at": reminder.due_at.isoformat(),
        }
    finally:
        db.close()


def reminder_cancel(*, user_id: str, reminder_id: str) -> dict:
    db = next(get_db())
    try:
        reminder = crud.cancel_reminder(db, user_id, reminder_id)
        if reminder is None:
            return {"error": "reminder not found"}
        return {"id": reminder.id, "status": reminder.status}
    finally:
        db.close()


ReminderCreateInput.model_rebuild()
ReminderListInput.model_rebuild()
ReminderGetInput.model_rebuild()
ReminderActionInput.model_rebuild()
ReminderSnoozeInput.model_rebuild()
