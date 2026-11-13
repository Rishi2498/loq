"""Reminder CRUD, ownership and timezone tests (Phase 4A).

Uses a redirected throwaway database so the developer database is
never touched. The clock is injected — no test waits for real time.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

import assistant.db as db_module
from assistant import crud, models
from assistant.db import init_db
from assistant.timeparse import localize_naive, resolve_due_at


@pytest.fixture
def fresh_db(monkeypatch):
    import os
    import tempfile

    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    init_db()
    yield path
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    db_module._engine = None
    db_module._SessionLocal = None
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def db(fresh_db):
    session = next(db_module.get_db())
    try:
        yield session
    finally:
        session.close()


NOW = datetime(2026, 11, 12, 12, 0, 0, tzinfo=timezone.utc)


def _create(db, user_id="user1", title="Call the client", due=None):
    return crud.create_reminder(
        db, user_id,
        type("RC", (), {
            "title": title,
            "due_at": due or (NOW + timedelta(hours=1)),
            "timezone": "Asia/Kolkata",
            "related_task_id": None,
        })(),
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def test_create_and_get_reminder(db):
    reminder = _create(db)
    fetched = crud.get_reminder(db, "user1", reminder.id)
    assert fetched is not None
    assert fetched.title == "Call the client"
    assert fetched.status == "scheduled"
    assert fetched.timezone == "Asia/Kolkata"
    assert fetched.due_at.tzinfo is not None


def test_list_reminders_scoped_to_owner(db):
    mine = _create(db, user_id="user1", title="mine")
    _create(db, user_id="user2", title="theirs")
    listed = crud.list_reminders(db, "user1")
    assert [r.id for r in listed] == [mine.id]


def test_list_reminders_status_filter(db):
    reminder = _create(db, user_id="user1")
    _create(db, user_id="user1", title="other")
    crud.complete_reminder(db, "user1", reminder.id)
    completed = crud.list_reminders(db, "user1", status="completed")
    assert len(completed) == 1
    assert completed[0].status == "completed"


def test_complete_sets_status_and_timestamp(db):
    reminder = _create(db)
    done = crud.complete_reminder(db, "user1", reminder.id)
    assert done.status == "completed"
    assert done.completed_at is not None


def test_snooze_moves_due_and_resets_notification(db):
    reminder = _create(db)
    reminder.last_notified_at = NOW
    db.commit()
    snoozed = crud.snooze_reminder(db, "user1", reminder.id, 30)
    assert snoozed.status == "snoozed"
    assert snoozed.last_notified_at is None
    assert snoozed.due_at > NOW + timedelta(minutes=29)


def test_cancel_reminder(db):
    reminder = _create(db)
    cancelled = crud.cancel_reminder(db, "user1", reminder.id)
    assert cancelled.status == "cancelled"


def test_ownership_isolation(db):
    reminder = _create(db, user_id="user1")
    assert crud.get_reminder(db, "user2", reminder.id) is None
    assert crud.complete_reminder(db, "user2", reminder.id) is None
    assert crud.snooze_reminder(db, "user2", reminder.id, 10) is None
    assert crud.cancel_reminder(db, "user2", reminder.id) is None


# ---------------------------------------------------------------------------
# Timezone handling
# ---------------------------------------------------------------------------

def test_naive_time_interpreted_in_reminder_timezone():
    due = resolve_due_at("2026-11-13T10:00:00", "Asia/Kolkata", now=NOW)
    # 10:00 IST == 04:30 UTC
    assert due.utcoffset() == timedelta(0)
    assert due == datetime(2026, 11, 13, 4, 30, tzinfo=timezone.utc)


def test_aware_time_converted_to_utc():
    due = resolve_due_at(
        "2026-11-13T10:00:00+05:30", "Asia/Kolkata", now=NOW
    )
    assert due == datetime(2026, 11, 13, 4, 30, tzinfo=timezone.utc)


def test_unknown_timezone_rejected():
    with pytest.raises(ValueError, match="Unknown timezone"):
        localize_naive(datetime(2026, 11, 13, 10, 0), "Mars/Olympus")


def test_past_time_rejected():
    with pytest.raises(ValueError, match="in the future"):
        resolve_due_at("2026-11-12T09:00:00+05:30", "Asia/Kolkata", now=NOW)


def test_unparseable_time_rejected():
    with pytest.raises(ValueError, match="Could not understand"):
        resolve_due_at("tomorrow morning", "Asia/Kolkata", now=NOW)


def test_empty_time_rejected():
    with pytest.raises(ValueError, match="required"):
        resolve_due_at("   ", "Asia/Kolkata", now=NOW)
