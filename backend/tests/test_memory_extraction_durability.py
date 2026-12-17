"""Durability of the memory extraction worker.

Strict-mode retries, durable committed claims with bounded attempts (crash
recovery), notification healing and the guarantee that processing never
creates a PersonalMemory.
"""

import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import assistant.db as db_module
import assistant.scheduler as scheduler_module
from assistant import crud, models
from assistant.db import init_db
from assistant.memory.extraction import MemoryExtractionService
from assistant.scheduler import (
    MEMORY_EXTRACTION_STALE_CLAIM_SECONDS,
    process_due_memory_extraction_jobs,
)

NOW = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)
TEXT = "User: My name is Alice and I live in Paris\nAssistant: noted"
STALE_STEP = timedelta(seconds=MEMORY_EXTRACTION_STALE_CLAIM_SECONDS + 1)


@pytest.fixture
def fresh_db(monkeypatch):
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


def _job(db, user_id="user1", text=TEXT, source="m1"):
    job, _ = crud.enqueue_memory_extraction_job(
        db, user_id=user_id, conversation_text=text,
        session_id="s1", source_message_id=source,
    )
    job.next_run_at = NOW
    db.commit()
    return job.id


def _row(db, job_id):
    db.expire_all()
    return db.query(models.MemoryExtractionJob).filter_by(id=job_id).one()


def _proposal(content="User's name is Alice."):
    return SimpleNamespace(
        category="profile", content=content, source_reference="m1",
        importance_score=8, confidence_score=9, reason="name",
    )


class _Extractor:
    def __init__(self, proposals=(), error=None):
        self.proposals = list(proposals)
        self.error = error
        self.raise_on_error = False
        self.calls = 0

    def extract(self, user_id, conversation_text, session_id=None, db=None):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.proposals


def _use(monkeypatch, extractor):
    monkeypatch.setattr(scheduler_module, "MemoryExtractionService", lambda: extractor)


def _notifications(db, user_id="user1"):
    db.expire_all()
    return (
        db.query(models.Notification)
        .filter_by(user_id=user_id, type="memory_proposals")
        .all()
    )


# --- the worker must be runnable ------------------------------------------


def test_worker_runs_and_reports_all_counters(db, monkeypatch):
    _use(monkeypatch, _Extractor())
    assert process_due_memory_extraction_jobs(db, now=NOW) == {
        "reclaimed": 0, "exhausted": 0, "processed": 0,
        "failed": 0, "proposals_created": 0,
    }


# --- strict mode: an LLM outage retries, it does not finish empty ----------


class _DownLLM:
    def generate(self, *args, **kwargs):
        raise ConnectionError("ollama is down")


class _GarbageLLM:
    def generate(self, *args, **kwargs):
        return "this is not json"


def _real_extractor_with(monkeypatch, llm):
    services = type("S", (), {"llm": llm})()
    monkeypatch.setattr("assistant.memory.extraction.get_services", lambda: services)


def test_llm_outage_retries_instead_of_marking_the_job_done(db, monkeypatch):
    job_id = _job(db)
    _real_extractor_with(monkeypatch, _DownLLM())

    stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["failed"] == 1 and stats["processed"] == 0
    row = _row(db, job_id)
    assert row.status == "pending"
    assert row.attempts == 1
    assert "ollama is down" in row.last_error
    assert row.next_run_at > NOW


def test_malformed_model_output_also_retries(db, monkeypatch):
    job_id = _job(db)
    _real_extractor_with(monkeypatch, _GarbageLLM())

    assert process_due_memory_extraction_jobs(db, now=NOW)["failed"] == 1
    assert _row(db, job_id).status == "pending"


def test_interactive_extract_still_degrades_to_no_proposals(monkeypatch):
    """Strict mode is opt-in: interactive callers keep the old behaviour."""
    _real_extractor_with(monkeypatch, _DownLLM())
    assert MemoryExtractionService().extract("user1", TEXT) == []
    _real_extractor_with(monkeypatch, _GarbageLLM())
    assert MemoryExtractionService().extract("user1", TEXT) == []


def test_worker_switches_the_extractor_to_strict_mode(db, monkeypatch):
    _job(db)
    extractor = _Extractor()
    _use(monkeypatch, extractor)
    process_due_memory_extraction_jobs(db, now=NOW)
    assert extractor.raise_on_error is True


# --- no automatic acceptance ----------------------------------------------


def test_processing_never_creates_a_personal_memory(db, monkeypatch):
    _job(db)
    _use(monkeypatch, _Extractor([_proposal()]))

    process_due_memory_extraction_jobs(db, now=NOW)

    db.expire_all()
    assert db.query(models.PersonalMemory).count() == 0
    item = db.query(models.MemoryProposalItem).one()
    assert item.status == "pending"
    assert item.accepted_memory_id is None


# --- notifications ----------------------------------------------------------


def test_proposals_notify_the_owner_once_even_across_jobs(db, monkeypatch):
    _job(db, source="m1")
    _job(db, text=TEXT + " and I work at Acme", source="m2")
    _use(monkeypatch, _Extractor([_proposal()]))

    process_due_memory_extraction_jobs(db, now=NOW)

    notes = _notifications(db)
    assert len(notes) == 1 and notes[0].read_at is None
    assert _notifications(db, "user2") == []


def test_no_proposals_means_no_notification(db, monkeypatch):
    _job(db)
    _use(monkeypatch, _Extractor([]))
    process_due_memory_extraction_jobs(db, now=NOW)
    assert _notifications(db) == []


def test_crash_between_saving_proposals_and_notifying_heals_on_retry(db, monkeypatch):
    job_id = _job(db)
    _use(monkeypatch, _Extractor([_proposal()]))

    def boom(*args, **kwargs):
        raise RuntimeError("notification table locked")

    with monkeypatch.context() as broken:
        broken.setattr(scheduler_module, "create_memory_proposals_notification", boom)
        stats = process_due_memory_extraction_jobs(db, now=NOW)

    assert stats["failed"] == 1
    row = _row(db, job_id)
    assert row.status == "pending" and row.attempts == 1
    assert _notifications(db) == []

    stats = process_due_memory_extraction_jobs(db, now=NOW + STALE_STEP)

    assert stats["processed"] == 1
    assert _row(db, job_id).status == "done"
    db.expire_all()
    assert db.query(models.MemoryProposalItem).count() == 1  # never duplicated
    assert len(_notifications(db)) == 1


# --- durable claims and crash recovery -------------------------------------


class _Crash(BaseException):
    """Simulates the process dying mid-extraction (not an Exception)."""


def _crash_once(db, monkeypatch, now):
    _use(monkeypatch, _Extractor(error=_Crash()))
    with pytest.raises(_Crash):
        process_due_memory_extraction_jobs(db, now=now)
    db.rollback()


def test_claim_is_committed_before_work_and_counts_an_attempt(db, monkeypatch):
    job_id = _job(db)
    _crash_once(db, monkeypatch, NOW)

    row = _row(db, job_id)
    assert row.status == "running"
    assert row.attempts == 1
    assert row.claimed_at is not None


def test_crashed_job_is_reclaimed_after_the_stale_window_and_finishes(db, monkeypatch):
    job_id = _job(db)
    _crash_once(db, monkeypatch, NOW)

    _use(monkeypatch, _Extractor([_proposal()]))
    stats = process_due_memory_extraction_jobs(db, now=NOW + STALE_STEP)

    assert stats["reclaimed"] == 1 and stats["processed"] == 1
    row = _row(db, job_id)
    assert row.status == "done" and row.attempts == 2


def test_job_that_always_kills_its_worker_eventually_fails(db, monkeypatch):
    """A poison job must not be retried forever."""
    job_id = _job(db)

    now = NOW
    for _ in range(3):  # max_attempts
        _crash_once(db, monkeypatch, now)
        now += STALE_STEP

    _use(monkeypatch, _Extractor([_proposal()]))
    stats = process_due_memory_extraction_jobs(db, now=now)

    assert stats["exhausted"] == 1 and stats["processed"] == 0
    row = _row(db, job_id)
    assert row.status == "failed" and row.attempts == 3
    assert "attempts exhausted" in row.last_error
    assert db.query(models.MemoryProposalItem).count() == 0


def test_second_worker_cannot_claim_a_running_job(db, monkeypatch):
    job_id = _job(db)
    _crash_once(db, monkeypatch, NOW)  # leaves the job 'running'

    extractor = _Extractor([_proposal()])
    _use(monkeypatch, extractor)
    stats = process_due_memory_extraction_jobs(db, now=NOW + timedelta(seconds=30))

    assert stats["processed"] == 0 and extractor.calls == 0
    assert _row(db, job_id).status == "running"


# --- owner isolation ---------------------------------------------------------


def test_each_users_proposals_and_notification_stay_separate(db, monkeypatch):
    _job(db, "user1", source="m1")
    other, _ = crud.enqueue_memory_extraction_job(
        db, user_id="user2", conversation_text=TEXT,
        session_id="s2", source_message_id="m2",
    )
    other.next_run_at = NOW
    db.commit()

    _use(monkeypatch, _Extractor([_proposal()]))
    process_due_memory_extraction_jobs(db, now=NOW)

    db.expire_all()
    owners = sorted(i.user_id for i in db.query(models.MemoryProposalItem).all())
    assert owners == ["user1", "user2"]
    assert len(_notifications(db, "user1")) == 1
    assert len(_notifications(db, "user2")) == 1
