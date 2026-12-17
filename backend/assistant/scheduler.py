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
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from assistant import crud, models
from assistant.db import get_db
from assistant.memory.extraction import MemoryExtractionService
from config.settings import settings

logger = logging.getLogger("LoqAI.Assistant.Scheduler")

#: Statuses that still need the scheduler's attention.
CLAIMABLE_STATUSES = ("scheduled", "snoozed")
MEMORY_EXTRACTION_CLAIMABLE_STATUSES = ("pending", "failed")
MEMORY_EXTRACTION_STALE_CLAIM_SECONDS = 600
MEMORY_EXTRACTION_BATCH_SIZE = 10
MEMORY_EXTRACTION_MAX_ATTEMPTS = 3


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


def process_due_memory_extraction_jobs(
    db: Session,
    now: datetime | None = None,
    batch_size: int = MEMORY_EXTRACTION_BATCH_SIZE,
) -> dict:
    """Claim and run due memory extraction jobs, persisting pending proposals.

    Never creates :class:`PersonalMemory`; results are proposal rows only,
    which the owner must explicitly accept or reject.

    * Claiming is atomic and durable: a guarded UPDATE flips the row to
      ``running`` (only while it is claimable, ``attempts < max_attempts``
      and owner-scoped), increments ``attempts`` and is COMMITTED before any
      LLM work. A worker that dies mid-job therefore still consumed an
      attempt, so a job that always kills its worker cannot loop forever.
    * Stale ``running`` claims (older than
      ``MEMORY_EXTRACTION_STALE_CLAIM_SECONDS``) are returned to ``pending``,
      or marked ``failed`` once their attempts are exhausted.
    * Proposals, the "review your suggestions" notification and the job's
      ``done`` status commit in ONE transaction, so a crash can neither
      lose the notification nor duplicate proposals (they also dedupe by
      ``(job_id, content_hash)``).
    * The extractor runs in strict mode: an LLM/parse failure raises and the
      job is retried with backoff instead of being marked done empty.

    Returns counts so callers and tests can assert behaviour without
    wall-clock waits.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    job_model = models.MemoryExtractionJob
    cutoff = now - timedelta(seconds=MEMORY_EXTRACTION_STALE_CLAIM_SECONDS)

    # Recover jobs whose worker died while holding the claim.
    stale = (
        db.query(job_model)
        .filter(
            job_model.status == "running",
            job_model.claimed_at.isnot(None),
            job_model.claimed_at <= cutoff,
        )
    )
    reclaimed = stale.filter(
        job_model.attempts < job_model.max_attempts
    ).update(
        {"status": "pending", "claimed_at": None, "updated_at": now},
        synchronize_session=False,
    )
    exhausted = stale.filter(
        job_model.attempts >= job_model.max_attempts
    ).update(
        {
            "status": "failed",
            "claimed_at": None,
            "last_error": "worker stopped before finishing; attempts exhausted",
            "updated_at": now,
        },
        synchronize_session=False,
    )
    if reclaimed or exhausted:
        db.commit()

    candidates = (
        db.query(job_model)
        .filter(
            job_model.status.in_(MEMORY_EXTRACTION_CLAIMABLE_STATUSES),
            job_model.next_run_at.isnot(None),
            job_model.next_run_at <= now,
            job_model.attempts < job_model.max_attempts,
        )
        .order_by(job_model.next_run_at.asc())
        .limit(batch_size)
        .all()
    )
    # Plain values: the claim commit below expires ORM instances.
    snapshots = [
        {
            "id": j.id,
            "user_id": j.user_id,
            "session_id": j.session_id,
            "source_message_id": j.source_message_id,
            "conversation_text": j.conversation_text,
            "attempts": j.attempts or 0,
            "max_attempts": j.max_attempts or MEMORY_EXTRACTION_MAX_ATTEMPTS,
        }
        for j in candidates
    ]

    processed = 0
    failed = 0
    proposals_created = 0

    for job in snapshots:
        claimed = (
            db.query(job_model)
            .filter(
                job_model.id == job["id"],
                job_model.user_id == job["user_id"],
                job_model.status.in_(MEMORY_EXTRACTION_CLAIMABLE_STATUSES),
                job_model.attempts < job_model.max_attempts,
            )
            .update(
                {
                    "status": "running",
                    "attempts": job_model.attempts + 1,
                    "claimed_at": now,
                    "updated_at": now,
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if not claimed:
            continue

        try:
            extractor = MemoryExtractionService()
            extractor.raise_on_error = True
            proposals = extractor.extract(
                user_id=job["user_id"],
                conversation_text=job["conversation_text"],
                session_id=job["session_id"],
                db=db,
            )
            proposal_dicts = [
                {
                    "category": p.category,
                    "content": p.content,
                    "source_reference": p.source_reference,
                    "importance_score": p.importance_score,
                    "confidence_score": p.confidence_score,
                    "reason": p.reason,
                }
                for p in proposals
            ]

            new_count = 0
            if proposal_dicts:
                before = crud.count_memory_proposal_items(
                    db, job["user_id"], status=None
                )
                crud.create_memory_proposal_items(
                    db,
                    user_id=job["user_id"],
                    job_id=job["id"],
                    session_id=job["session_id"],
                    source_message_id=job["source_message_id"],
                    proposals=proposal_dicts,
                    commit=False,
                )
                new_count = (
                    crud.count_memory_proposal_items(
                        db, job["user_id"], status=None
                    )
                    - before
                )

            if new_count > 0:
                crud.create_notification(
                    db,
                    job["user_id"],
                    type="memory_proposals",
                    title="Memory suggestions to review",
                    body=(
                        f"{new_count} new memory suggestion"
                        f"{'s' if new_count != 1 else ''} waiting for your "
                        "review. Nothing is saved until you accept it."
                    ),
                )

            db.query(job_model).filter(
                job_model.id == job["id"],
                job_model.user_id == job["user_id"],
            ).update(
                {
                    "status": "done",
                    "completed_at": now,
                    "claimed_at": None,
                    "updated_at": now,
                },
                synchronize_session=False,
            )
            db.commit()
            processed += 1
            proposals_created += new_count
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            error = str(exc)[:500]
            new_attempts = job["attempts"] + 1
            if new_attempts >= job["max_attempts"]:
                values = {
                    "status": "failed",
                    "attempts": new_attempts,
                    "last_error": error,
                    "claimed_at": None,
                    "updated_at": now,
                }
            else:
                values = {
                    "status": "pending",
                    "attempts": new_attempts,
                    "last_error": error,
                    "claimed_at": None,
                    "next_run_at": now
                    + timedelta(seconds=MEMORY_EXTRACTION_STALE_CLAIM_SECONDS),
                    "updated_at": now,
                }
            db.query(job_model).filter(
                job_model.id == job["id"],
                job_model.user_id == job["user_id"],
            ).update(values, synchronize_session=False)
            db.commit()
            failed += 1
            logger.warning(
                "Memory extraction job %s failed (attempt %s/%s): %s",
                job["id"],
                new_attempts,
                job["max_attempts"],
                error,
            )

    return {
        "reclaimed": reclaimed,
        "exhausted": exhausted,
        "processed": processed,
        "failed": failed,
        "proposals_created": proposals_created,
    }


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
            return {
                "reminders": process_due_reminders(db),
                "memory_extraction": process_due_memory_extraction_jobs(db),
            }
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
