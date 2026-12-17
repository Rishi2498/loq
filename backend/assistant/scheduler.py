"""Database-backed reminder and research scheduler.

Design (deliberately dependency-free):
  * The database is the source of truth â€” the scheduler only scans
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
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from assistant import crud, models, research
from assistant.db import get_db
from assistant.memory.extraction import MemoryExtractionService
from assistant.crud import create_memory_proposals_notification
from config.settings import settings

logger = logging.getLogger("LoqAI.Assistant.Scheduler")

#: Statuses that still need the scheduler's attention.
CLAIMABLE_STATUSES = ("scheduled", "snoozed")
RESEARCH_CLAIMABLE_STATUSES = ("scheduled",)
RESEARCH_STALE_CLAIM_SECONDS = 600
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


def process_due_research(
    db: Session,
    now: datetime | None = None,
    batch_size: int = 20,
) -> dict:
    """Run due research schedules through the existing brief service."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(seconds=RESEARCH_STALE_CLAIM_SECONDS)

    reclaimed = (
        db.query(research.ResearchSchedule)
        .filter(
            research.ResearchSchedule.status == "running",
            research.ResearchSchedule.claimed_at.isnot(None),
            research.ResearchSchedule.claimed_at <= cutoff,
        )
        .update(
            {
                "status": "scheduled",
                "claimed_at": None,
                "updated_at": now,
            },
            synchronize_session=False,
        )
    )
    if reclaimed:
        db.commit()

    candidates = (
        db.query(research.ResearchSchedule)
        .filter(
            research.ResearchSchedule.status.in_(RESEARCH_CLAIMABLE_STATUSES),
            research.ResearchSchedule.due_at <= now,
        )
        .order_by(research.ResearchSchedule.due_at.asc())
        .limit(batch_size)
        .all()
    )
    executed = 0
    failed = 0
    for schedule in candidates:
        due_at = schedule.due_at
        claimed = (
            db.query(research.ResearchSchedule)
            .filter(
                research.ResearchSchedule.id == schedule.id,
                research.ResearchSchedule.status == "scheduled",
                research.ResearchSchedule.due_at <= now,
            )
            .update(
                {"status": "running", "claimed_at": now, "updated_at": now},
                synchronize_session=False,
            )
        )
        if not claimed:
            continue

        run = research.ResearchScheduleRun(
            id=secrets.token_hex(16),
            schedule_id=schedule.id,
            user_id=schedule.user_id,
            due_at=due_at,
            status="running",
            created_at=now,
        )
        db.add(run)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            db.query(research.ResearchSchedule).filter(
                research.ResearchSchedule.id == schedule.id,
            ).update(
                {
                    "status": "failed",
                    "claimed_at": None,
                    "last_error": "Duplicate run already recorded for this due time.",
                    "updated_at": now,
                },
                synchronize_session=False,
            )
            db.commit()
            failed += 1
            continue

        try:
            sources = json.loads(schedule.sources or "[]")
            brief = research.create_brief(
                db,
                schedule.user_id,
                research.ResearchBriefCreate(topic=schedule.topic, sources=sources),
            )
            run.status = brief.status
            run.brief_id = brief.id
            run.error = None
            run.finished_at = now
            schedule.last_run_at = now
            schedule.last_brief_id = brief.id
            schedule.last_error = None
            schedule.claimed_at = None
            schedule.updated_at = now
            if schedule.interval_minutes:
                schedule.status = "scheduled"
                schedule.due_at = now + timedelta(minutes=schedule.interval_minutes)
            else:
                schedule.status = "completed"
            db.commit()
            executed += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            error = str(exc)[:500]
            db.query(research.ResearchScheduleRun).filter(
                research.ResearchScheduleRun.id == run.id,
            ).update(
                {"status": "failed", "error": error, "finished_at": now},
                synchronize_session=False,
            )
            db.query(research.ResearchSchedule).filter(
                research.ResearchSchedule.id == schedule.id,
            ).update(
                {
                    "status": "failed",
                    "claimed_at": None,
                    "last_error": error,
                    "updated_at": now,
                },
                synchronize_session=False,
            )
            db.commit()
            failed += 1

    return {
        "reclaimed": reclaimed,
        "executed": executed,
        "failed": failed,
    }


class _JobSnapshot(NamedTuple):
    id: str
    user_id: str
    session_id: str | None
    source_message_id: str | None
    conversation_text: str
    attempts: int
    max_attempts: int | None


def process_due_memory_extraction_jobs(
    db: Session,
    now: datetime | None = None,
    batch_size: int = MEMORY_EXTRACTION_BATCH_SIZE,
) -> dict:
    """Claim and run due memory extraction jobs, persisting pending proposals.

    Never creates :class:`PersonalMemory`; results are proposal rows only.
    Idempotent: re-running a job does not duplicate proposals because
    ``create_memory_proposal_items`` dedupes by (job_id, content_hash).

    Claiming is atomic and durable: the row is flipped to ``status='running'``
    with a guarded UPDATE (rowcount check) that also verifies
    ``attempts < max_attempts`` and owner scope, increments ``attempts`` and
    is COMMITTED before any LLM work. A worker that dies mid-job therefore
    still consumed an attempt, so a job that always kills its worker cannot
    loop forever. Stale running jobs (claimed_at older than
    ``MEMORY_EXTRACTION_STALE_CLAIM_SECONDS``) return to ``pending``, or are
    marked ``failed`` once their attempts are exhausted.

    The extractor runs in strict mode: an LLM or parse failure raises and the
    job is retried with backoff instead of being marked done with nothing
    extracted.

    Returns counts so callers and tests can assert behaviour without
    wall-clock waits.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(seconds=MEMORY_EXTRACTION_STALE_CLAIM_SECONDS)

    # Reclaim stale running jobs so they can be retried by another worker.
    job_model = models.MemoryExtractionJob
    stale = db.query(job_model).filter(
        job_model.status == "running",
        job_model.claimed_at.isnot(None),
        job_model.claimed_at <= cutoff,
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
        db.query(models.MemoryExtractionJob)
        .filter(
            models.MemoryExtractionJob.status.in_(MEMORY_EXTRACTION_CLAIMABLE_STATUSES),
            models.MemoryExtractionJob.next_run_at.isnot(None),
            models.MemoryExtractionJob.next_run_at <= now,
            models.MemoryExtractionJob.attempts < models.MemoryExtractionJob.max_attempts,
        )
        .order_by(models.MemoryExtractionJob.next_run_at.asc())
        .limit(batch_size)
        .all()
    )
    # Plain values: the claim commit below expires ORM instances, and the
    # failure path must use the attempt count from BEFORE the claim.
    candidates = [
        _JobSnapshot(
            id=j.id,
            user_id=j.user_id,
            session_id=j.session_id,
            source_message_id=j.source_message_id,
            conversation_text=j.conversation_text,
            attempts=j.attempts or 0,
            max_attempts=j.max_attempts,
        )
        for j in candidates
    ]
    processed = 0
    failed = 0
    proposals_created = 0
    for job in candidates:
        claimed = (
            db.query(models.MemoryExtractionJob)
            .filter(
                models.MemoryExtractionJob.id == job.id,
                models.MemoryExtractionJob.user_id == job.user_id,
                models.MemoryExtractionJob.status.in_(MEMORY_EXTRACTION_CLAIMABLE_STATUSES),
                models.MemoryExtractionJob.attempts < models.MemoryExtractionJob.max_attempts,
            )
            .update(
                {
                    "status": "running",
                    "attempts": models.MemoryExtractionJob.attempts + 1,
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
                user_id=job.user_id,
                conversation_text=job.conversation_text,
                session_id=job.session_id,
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
            if proposal_dicts:
                created = crud.create_memory_proposal_items(
                    db,
                    user_id=job.user_id,
                    job_id=job.id,
                    session_id=job.session_id,
                    source_message_id=job.source_message_id,
                    proposals=proposal_dicts,
                    commit=True,
                )
                proposals_created += len(created)
                if created:
                    create_memory_proposals_notification(db, job.user_id)

            db.query(models.MemoryExtractionJob).filter(
                models.MemoryExtractionJob.id == job.id,
                models.MemoryExtractionJob.user_id == job.user_id,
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
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            error = str(exc)[:500]
            new_attempts = job.attempts + 1
            max_attempts = job.max_attempts or MEMORY_EXTRACTION_MAX_ATTEMPTS
            if new_attempts >= max_attempts:
                db.query(models.MemoryExtractionJob).filter(
                    models.MemoryExtractionJob.id == job.id,
                    models.MemoryExtractionJob.user_id == job.user_id,
                ).update(
                    {
                        "status": "failed",
                        "attempts": new_attempts,
                        "last_error": error,
                        "claimed_at": None,
                        "updated_at": now,
                    },
                    synchronize_session=False,
                )
            else:
                db.query(models.MemoryExtractionJob).filter(
                    models.MemoryExtractionJob.id == job.id,
                    models.MemoryExtractionJob.user_id == job.user_id,
                ).update(
                    {
                        "status": "pending",
                        "attempts": new_attempts,
                        "last_error": error,
                        "claimed_at": None,
                        "next_run_at": now + timedelta(seconds=MEMORY_EXTRACTION_STALE_CLAIM_SECONDS),
                        "updated_at": now,
                    },
                    synchronize_session=False,
                )
            db.commit()
            failed += 1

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
                "research": process_due_research(db),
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
