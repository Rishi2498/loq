"""Database-backed reminder scheduler.

Design (deliberately dependency-free):
  * The database is the source of truth — the scheduler only scans
    ``personal_reminders`` for rows whose ``due_at`` has passed, so
    reminders survive restarts and multiple workers (API process and
    standalone ``python -m assistant.scheduler``) share one queue.
  * Claiming is atomic: the row is flipped to ``status='due'`` with a
    guarded ``UPDATE`` (rowcount check). If another worker claimed the
    row first, the guard matches zero rows and this worker skips it.
    SQLite serialises writers, so the flip + notification insert +
    ``last_notified_at`` commit as one transaction: a reminder is never
    marked delivered without its notification, and a notification is
    never delivered twice for the same due cycle (the unique
    ``(reminder_id, due_at)`` constraint in ``Notification`` is the
    backstop).
  * Overdue catch-up after restart is free: the scan is not time-boxed
    to "recent", it is "past due and not yet delivered".
  * A reminder whose processing raises is marked ``failed`` so a broken
    row cannot be retried forever; the loop itself is exception-guarded
    and never crashes the API process.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from assistant import crud, models
from assistant.db import get_db
from config.settings import settings

logger = logging.getLogger("LoqAI.Assistant.Scheduler")

#: Statuses that still need the scheduler's attention.
CLAIMABLE_STATUSES = ("scheduled", "snoozed")


def process_due_reminders(
    db: Session,
    now: datetime | None = None,
    batch_size: int = 50,
) -> dict:
    """Claim and notify every due reminder visible in ``db``.

    ``now`` is injectable for tests (clock mocking). Returns counts so
    callers and tests can assert behaviour without wall-clock waits.
    """
    now = now or datetime.now(timezone.utc)
    candidates = (
        db.query(models.PersonalReminder)
        .filter(
            models.PersonalReminder.status.in_(CLAIMABLE_STATUSES),
            models.PersonalReminder.due_at.isnot(None),
            models.PersonalReminder.due_at <= now,
        )
        .order_by(models.PersonalReminder.due_at.asc())
        .limit(batch_size)
        .all()
    )
    delivered = 0
    failed = 0
    for reminder in candidates:
        try:
            # Atomic claim: only the worker whose UPDATE matches the
            # still-unclaimed row proceeds (rowcount == 1).
            claimed = (
                db.query(models.PersonalReminder)
                .filter(
                    models.PersonalReminder.id == reminder.id,
                    models.PersonalReminder.user_id == reminder.user_id,
                    models.PersonalReminder.status.in_(CLAIMABLE_STATUSES),
                )
                .update(
                    {"status": "due", "updated_at": now},
                    synchronize_session=False,
                )
            )
            if not claimed:
                continue
            crud.create_notification(
                db,
                reminder.user_id,
                title=reminder.title,
                body=f"Due {reminder.due_at.isoformat()}",
                reminder_id=reminder.id,
                due_at=reminder.due_at,
            )
            # The cycle is delivered (or was already delivered by the
            # duplicate backstop); either way this due cycle is done.
            reminder.last_notified_at = now
            db.commit()
            delivered += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            failed += 1
            _mark_failed(db, reminder, exc)
    return {
        "due": len(candidates),
        "delivered": delivered,
        "failed": failed,
    }


def _mark_failed(db: Session, reminder: models.PersonalReminder, exc: Exception) -> None:
    """Persistently-failed reminder: never retried, logged for the owner."""
    try:
        db.query(models.PersonalReminder).filter(
            models.PersonalReminder.id == reminder.id,
            models.PersonalReminder.user_id == reminder.user_id,
        ).update(
            {"status": "failed", "updated_at": datetime.now(timezone.utc)},
            synchronize_session=False,
        )
        db.commit()
        logger.warning(
            "Reminder %s marked failed after delivery error: %s",
            reminder.id,
            exc,
        )
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.error("Could not mark reminder %s failed", reminder.id, exc_info=True)


class ReminderScheduler:
    """Async polling loop; the DB stays the source of truth."""

    def __init__(self, interval_seconds: float | None = None) -> None:
        self.interval = (
            interval_seconds or settings.ASSISTANT_SCHEDULER_INTERVAL_SECONDS
        )
        self._task: asyncio.Task | None = None

    def tick(self) -> dict:
        """One scan, usable from any thread."""
        db = next(get_db())
        try:
            return process_due_reminders(db)
        finally:
            db.close()

    async def _loop(self) -> None:
        logger.info(
            "Reminder scheduler started (interval=%.1fs)", self.interval
        )
        try:
            while True:
                await asyncio.sleep(self.interval)
                try:
                    await asyncio.to_thread(self.tick)
                except Exception:  # noqa: BLE001
                    # One bad tick never kills the scheduler or the API.
                    logger.warning("Reminder tick failed", exc_info=True)
        except asyncio.CancelledError:
            logger.info("Reminder scheduler stopped.")
            raise

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


#: Singleton used by the API lifespan and the standalone runner.
scheduler = ReminderScheduler()


def start_scheduler() -> None:
    """Start the scheduler inside a running asyncio loop (lifespan)."""
    if not settings.ASSISTANT_SCHEDULER_ENABLED or settings.TEST_MODE:
        return
    scheduler.start()


async def stop_scheduler() -> None:
    await scheduler.stop()


def _run_standalone() -> None:
    """Run the scheduler without the API server.

    Usage (from ``backend/``):
        python -m assistant.scheduler
    """

    async def main() -> None:
        scheduler.start()
        await asyncio.Event().wait()  # run until interrupted

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Reminder scheduler shut down (standalone).")


if __name__ == "__main__":
    _run_standalone()
