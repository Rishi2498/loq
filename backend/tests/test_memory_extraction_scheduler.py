"""M13.4 memory extraction scheduler worker tests.

All clocks are injected via the ``now`` parameter. Uses a redirected
throwaway database. The extractor is monkeypatched so no LLM service is
required.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import assistant.db as db_module
import assistant.scheduler as scheduler_module
from assistant import crud, models
from assistant.db import init_db
from assistant.scheduler import process_due_memory_extraction_jobs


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


NOW = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)


def _enqueue(
    db,
    *,
    user_id="user1",
    conversation_text="User: My name is Alice\nAssistant: noted",
    session_id="s1",
    source_message_id="m1",
    next_run_at=None,
):
    """Create a pending job via the real CRUD path (sets request_key)."""
    job, _ = crud.enqueue_memory_extraction_job(
        db,
        user_id=user_id,
        conversation_text=conversation_text,
        session_id=session_id,
        source_message_id=source_message_id,
    )
    if next_run_at is not None:
        job.next_run_at = next_run_at
        db.commit()
    return job


def _direct_job(
    db,
    *,
    user_id="user1",
    conversation_text="User: My name is Alice\nAssistant: noted",
    session_id="s1",
    source_message_id="m1",
    request_key="rk-test",
    status="pending",
    attempts=0,
    max_attempts=3,
    next_run_at=None,
    claimed_at=None,
):
    """Insert a job directly (for non-pending statuses)."""
    job = models.MemoryExtractionJob(
        id="job-direct",
        user_id=user_id,
        session_id=session_id,
        source_message_id=source_message_id,
        request_key=request_key,
        conversation_text=conversation_text,
        status=status,
        attempts=attempts,
        max_attempts=max_attempts,
        next_run_at=next_run_at or NOW,
        claimed_at=claimed_at,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


class _FakeExtractor:
    def __init__(self, proposals=None, should_raise=False):
        self.proposals = proposals or []
        self.should_raise = should_raise
        self.calls = []

    def extract(self, user_id, conversation_text, session_id=None, db=None):
        self.calls.append((user_id, conversation_text, session_id))
        if self.should_raise:
            raise RuntimeError("LLM unavailable")
        return self.proposals


def _proposal(
    category="profile",
    content="User's name is Alice.",
    source_reference="m1",
    importance_score=8,
    confidence_score=9,
    reason="name",
):
    return SimpleNamespace(
        category=category,
        content=content,
        source_reference=source_reference,
        importance_score=importance_score,
        confidence_score=confidence_score,
        reason=reason,
    )


# ---------------------------------------------------------------------------
# Successful processing
# ---------------------------------------------------------------------------

def test_processes_job_and_creates_proposals(db, monkeypatch):
    job = _enqueue(db, next_run_at=NOW)
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["processed"] == 1
    assert stats["failed"] == 0
    assert stats["proposals_created"] == 1
    assert extractor.calls == [("user1", job.conversation_text, "s1")]

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).filter_by(id=job.id).first()
    assert row.status == "done"
    assert row.completed_at is not None
    assert row.claimed_at is None

    pending = crud.list_memory_proposal_items(db, "user1", status="pending")
    assert len(pending) == 1
    assert pending[0].content == "User's name is Alice."
    # No PersonalMemory created.
    assert crud.list_memories(db, "user1") == []


def test_zero_proposals_marks_job_done(db, monkeypatch):
    job = _enqueue(db, next_run_at=NOW)
    extractor = _FakeExtractor(proposals=[])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["processed"] == 1
    assert stats["proposals_created"] == 0

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).filter_by(id=job.id).first()
    assert row.status == "done"

    pending = crud.list_memory_proposal_items(db, "user1", status="pending")
    assert pending == []


def test_future_job_not_touched(db, monkeypatch):
    _enqueue(db, next_run_at=NOW + timedelta(hours=1))

    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["processed"] == 0
    assert stats["reclaimed"] == 0

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).first()
    assert row.status == "pending"


# ---------------------------------------------------------------------------
# Bounded batch
# ---------------------------------------------------------------------------

def test_bounded_batch_respects_limit(db, monkeypatch):
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    for i in range(5):
        _enqueue(db, conversation_text=f"User: fact {i}\nAssistant: ok", next_run_at=NOW)

    stats = process_due_memory_extraction_jobs(db, now=NOW, batch_size=3)

    assert stats["processed"] == 3
    assert stats["proposals_created"] == 3

    pending = crud.list_memory_proposal_items(db, "user1", status="pending")
    assert len(pending) == 3


# ---------------------------------------------------------------------------
# Competing claims
# ---------------------------------------------------------------------------

def test_already_running_job_is_skipped(db, monkeypatch):
    _direct_job(db, status="running", claimed_at=NOW, request_key="rk-running")
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["processed"] == 0
    assert stats["failed"] == 0
    assert stats["reclaimed"] == 0


# ---------------------------------------------------------------------------
# Retry on failure
# ---------------------------------------------------------------------------

def test_failed_extraction_increments_attempts_and_retries(db, monkeypatch):
    job = _enqueue(db, next_run_at=NOW)
    extractor = _FakeExtractor(should_raise=True)
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["failed"] == 1
    assert stats["processed"] == 0

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).filter_by(id=job.id).first()
    assert row.status == "pending"
    assert row.attempts == 1
    assert row.last_error == "LLM unavailable"
    assert row.next_run_at > NOW
    assert row.claimed_at is None


# ---------------------------------------------------------------------------
# Terminal failure
# ---------------------------------------------------------------------------

def test_max_attempts_marks_job_failed(db, monkeypatch):
    job = _enqueue(db, next_run_at=NOW)
    # Set attempts to max_attempts - 1 so this run hits the limit.
    db.query(models.MemoryExtractionJob).filter_by(id=job.id).update(
        {"attempts": 2}, synchronize_session=False
    )
    db.commit()
    db.expire_all()
    job = db.query(models.MemoryExtractionJob).filter_by(id=job.id).first()

    extractor = _FakeExtractor(should_raise=True)
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["failed"] == 1

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).filter_by(id=job.id).first()
    assert row.status == "failed"
    assert row.attempts == 3
    assert row.last_error == "LLM unavailable"
    assert row.claimed_at is None


# ---------------------------------------------------------------------------
# Stale recovery
# ---------------------------------------------------------------------------

def test_stale_running_job_is_reclaimed_and_retried(db, monkeypatch):
    old_claimed = NOW - timedelta(seconds=700)
    _direct_job(
        db, status="running", claimed_at=old_claimed, request_key="rk-stale"
    )
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["reclaimed"] == 1
    assert stats["processed"] == 1

    db.expire_all()
    row = db.query(models.MemoryExtractionJob).first()
    assert row.status == "done"


def test_recently_claimed_job_is_not_reclaimed(db, monkeypatch):
    recent_claimed = NOW - timedelta(seconds=100)
    _direct_job(
        db, status="running", claimed_at=recent_claimed, request_key="rk-recent"
    )
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["reclaimed"] == 0
    assert stats["processed"] == 0


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

def test_second_tick_does_not_duplicate_proposals(db, monkeypatch):
    job = _enqueue(db, next_run_at=NOW)
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    first = process_due_memory_extraction_jobs(db, now=NOW)
    second = process_due_memory_extraction_jobs(db, now=NOW)

    assert first["processed"] == 1
    assert second["processed"] == 0

    pending = crud.list_memory_proposal_items(db, "user1", status="pending")
    assert len(pending) == 1


# ---------------------------------------------------------------------------
# Owner isolation
# ---------------------------------------------------------------------------

def test_jobs_are_owner_scoped(db, monkeypatch):
    _enqueue(
        db,
        user_id="user1",
        conversation_text="User: name is Alice\nAssistant: ok",
        source_message_id="m1-u1",
        next_run_at=NOW,
    )
    _enqueue(
        db,
        user_id="user2",
        conversation_text="User: name is Bob\nAssistant: ok",
        source_message_id="m1-u2",
        next_run_at=NOW,
    )
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["processed"] == 2

    pending_u1 = crud.list_memory_proposal_items(db, "user1", status="pending")
    pending_u2 = crud.list_memory_proposal_items(db, "user2", status="pending")
    assert len(pending_u1) == 1
    assert len(pending_u2) == 1


# ---------------------------------------------------------------------------
# tick() integration
# ---------------------------------------------------------------------------

def test_tick_includes_memory_extraction(db, monkeypatch):
    _enqueue(db, next_run_at=NOW)
    extractor = _FakeExtractor(proposals=[_proposal()])
    monkeypatch.setattr(
        scheduler_module, "MemoryExtractionService", lambda: extractor
    )

    result = scheduler_module.scheduler.tick()

    assert "memory_extraction" in result
    assert result["memory_extraction"]["processed"] == 1
    assert "reminders" in result
