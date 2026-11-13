"""Scheduler tests (Phase 4A).

All clocks are injected via the ``now`` parameter — no test waits for
real scheduled time. Uses a redirected throwaway database.
"""

from datetime import datetime, timedelta, timezone

import pytest

import assistant.db as db_module
import assistant.scheduler as scheduler_module
from assistant import crud, models
from assistant.db import init_db
from assistant.scheduler import process_due_reminders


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


def _reminder(db, *, due, status="scheduled", user_id="user1", title="Call the client"):
    reminder = models.PersonalReminder(
        id=f"r-{title.replace(' ', '-').lower()}-{user_id}",
        user_id=user_id,
        title=title,
        due_at=due,
        timezone="Asia/Kolkata",
        status=status,
    )
    db.add(reminder)
    db.commit()
    return reminder


def _notifications(db, user_id="user1"):
    return db.query(models.Notification).filter(
        models.Notification.user_id == user_id
    ).all()


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------

def test_due_reminder_is_delivered(db):
    _reminder(db, due=NOW - timedelta(minutes=5))
    stats = process_due_reminders(db, now=NOW)
    assert stats["delivered"] == 1
    notifications = _notifications(db)
    assert len(notifications) == 1
    assert notifications[0].title == "Call the client"
    assert notifications[0].reminder_id.startswith("r-call-the-client")
    db.expire_all()
    reminder = db.query(models.PersonalReminder).first()
    assert reminder.status == "due"
    assert reminder.last_notified_at == NOW


def test_future_reminder_not_touched(db):
    _reminder(db, due=NOW + timedelta(hours=1))
    stats = process_due_reminders(db, now=NOW)
    assert stats["due"] == 0 and stats["delivered"] == 0
    assert _notifications(db) == []


def test_snoozed_reminder_delivered_when_due(db):
    _reminder(db, due=NOW, status="snoozed")
    stats = process_due_reminders(db, now=NOW)
    assert stats["delivered"] == 1


def test_restart_recovery_delivers_overdue(db):
    # Reminder created while the server was down: due_at is in the past.
    _reminder(db, due=NOW - timedelta(days=2))
    stats = process_due_reminders(db, now=NOW)
    assert stats["delivered"] == 1


def test_ownership_scoped_delivery(db):
    _reminder(db, due=NOW - timedelta(minutes=5), user_id="user1")
    _reminder(db, due=NOW - timedelta(minutes=5), user_id="user2", title="Other")
    process_due_reminders(db, now=NOW)
    all_notifications = db.query(models.Notification).all()
    users = {n.user_id for n in all_notifications}
    assert users == {"user1", "user2"}
    mine = [n for n in all_notifications if n.user_id == "user1"]
    assert all(n.title == "Call the client" for n in mine)


# ---------------------------------------------------------------------------
# Duplicate protection
# ---------------------------------------------------------------------------

def test_second_tick_does_not_duplicate(db):
    _reminder(db, due=NOW - timedelta(minutes=5))
    first = process_due_reminders(db, now=NOW)
    second = process_due_reminders(db, now=NOW)
    assert first["delivered"] == 1
    assert second["delivered"] == 0
    assert len(_notifications(db)) == 1


def test_two_workers_cannot_claim_same_reminder(db):
    _reminder(db, due=NOW - timedelta(minutes=5))
    # Worker A claims and commits.
    session_a = next(db_module.get_db())
    try:
        first = process_due_reminders(session_a, now=NOW)
        assert first["delivered"] == 1
    finally:
        session_a.close()
    # Worker B sees the committed state: nothing left to claim.
    session_b = next(db_module.get_db())
    try:
        second = process_due_reminders(session_b, now=NOW)
        assert second["delivered"] == 0
    finally:
        session_b.close()
    assert len(_notifications(db)) == 1


def test_snooze_starts_new_notification_cycle(db):
    reminder = _reminder(db, due=NOW - timedelta(minutes=5))
    process_due_reminders(db, now=NOW)
    # User snoozes for 30 minutes: new due_at, new cycle.
    snoozed = crud.snooze_reminder(db, "user1", reminder.id, 30)
    later = snoozed.due_at + timedelta(minutes=1)
    stats = process_due_reminders(db, now=later)
    assert stats["delivered"] == 1
    assert len(_notifications(db)) == 2


# ---------------------------------------------------------------------------
# Failure handling
# ---------------------------------------------------------------------------

def test_delivery_failure_marks_reminder_failed(db, monkeypatch):
    reminder = _reminder(db, due=NOW - timedelta(minutes=5))

    def boom(*args, **kwargs):
        raise RuntimeError("notification service down")

    monkeypatch.setattr(
        scheduler_module.crud, "create_notification", boom
    )
    stats = process_due_reminders(db, now=NOW)
    assert stats["failed"] == 1
    db.expire_all()
    row = db.query(models.PersonalReminder).first()
    assert row.id == reminder.id
    assert row.status == "failed"
    assert _notifications(db) == []


def test_failed_reminder_not_retried(db, monkeypatch):
    _reminder(db, due=NOW - timedelta(minutes=5))
    monkeypatch.setattr(
        scheduler_module.crud, "create_notification",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")),
    )
    process_due_reminders(db, now=NOW)
    stats = process_due_reminders(db, now=NOW)
    assert stats["due"] == 0


def test_scheduler_loop_survives_tick_errors():
    import asyncio

    async def scenario():
        sched = scheduler_module.ReminderScheduler(interval_seconds=0.01)
        calls = {"n": 0}

        def bad_tick():
            calls["n"] += 1
            raise RuntimeError("boom")

        sched.tick = bad_tick
        sched.start()
        await asyncio.sleep(0.08)
        assert sched._task is not None and not sched._task.done()
        await scheduler_module.stop_scheduler()
        # Multiple ticks ran despite every one failing.
        assert calls["n"] >= 2

    asyncio.run(scenario())


def test_stop_scheduler_when_never_started():
    import asyncio

    async def scenario():
        await scheduler_module.stop_scheduler()  # must not raise

    asyncio.run(scenario())
