import os
import socket
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

import assistant.db as db_module
import assistant.research as research_module
from assistant.db import get_db, init_db
from assistant.research import (
    ResearchBriefCreate,
    ResearchError,
    ResearchScheduleCreate,
    ResearchScheduleUpdate,
    cancel_schedule,
    create_brief,
    create_schedule,
    delete_brief,
    export_markdown,
    get_brief,
    get_schedule,
    list_briefs,
    list_schedules,
    update_schedule,
)
from assistant.scheduler import process_due_research


@pytest.fixture
def fresh_db(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    init_db()
    yield
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    os.unlink(path)


class FakeResponse:
    status_code = 200
    headers = {"content-type": "text/html; charset=utf-8"}
    encoding = "utf-8"
    apparent_encoding = "utf-8"
    content = (
        b"<html><head><title>Example Source</title></head>"
        b"<body><script>ignored()</script><p>Retrieved source text about the topic.</p></body></html>"
    )


def _public_dns(*args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


def test_create_research_brief_uses_only_retrieved_text(fresh_db, monkeypatch):
    import assistant.research as research_module

    monkeypatch.setattr(research_module.socket, "getaddrinfo", _public_dns)
    monkeypatch.setattr(research_module.requests, "get", lambda *a, **k: FakeResponse())
    db = next(get_db())
    try:
        brief = create_brief(db, "user1", ResearchBriefCreate(
            topic="Local research", sources=["https://example.com/article"]
        ))
        assert brief.status == "completed"
        assert brief.source_count == 1
        assert "[1] Example Source" in brief.summary
        assert "Retrieved source text about the topic." in brief.summary
        assert len(list_briefs(db, "user1")) == 1
        with pytest.raises(ResearchError):
            get_brief(db, "user2", brief.id)
        assert "https://example.com/article" in export_markdown(brief)
        assert delete_brief(db, "user1", brief.id) is True
        assert list_briefs(db, "user1") == []
    finally:
        db.close()


def test_private_source_url_is_rejected(fresh_db, monkeypatch):
    import assistant.research as research_module

    monkeypatch.setattr(
        research_module.socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))],
    )
    db = next(get_db())
    try:
        brief = create_brief(
            db,
            "user1",
            ResearchBriefCreate(topic="Unsafe", sources=["https://127.0.0.1/x"]),
        )
        assert brief.status == "no_sources"
        assert "Private or local" in brief.summary
    finally:
        db.close()


NOW = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)


def _mock_public_source(monkeypatch):
    monkeypatch.setattr(research_module.socket, "getaddrinfo", _public_dns)
    monkeypatch.setattr(research_module.requests, "get", lambda *a, **k: FakeResponse())


def test_research_schedule_crud_is_owner_scoped(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Scheduled research",
            sources=["https://example.com/article"],
            due_at=NOW,
        ))
        assert schedule.status == "scheduled"
        assert len(list_schedules(db, "user1")) == 1
        assert list_schedules(db, "user2") == []

        with pytest.raises(ResearchError):
            get_schedule(db, "user2", schedule.id)
        with pytest.raises(ResearchError):
            update_schedule(db, "user2", schedule.id, ResearchScheduleUpdate(action="pause"))
        with pytest.raises(ResearchError):
            cancel_schedule(db, "user2", schedule.id)

        paused = update_schedule(db, "user1", schedule.id, ResearchScheduleUpdate(action="pause"))
        assert paused.status == "paused"
        assert process_due_research(db, now=NOW)["executed"] == 0
        resumed = update_schedule(db, "user1", schedule.id, ResearchScheduleUpdate(action="resume"))
        assert resumed.status == "scheduled"
        cancelled = cancel_schedule(db, "user1", schedule.id)
        assert cancelled.status == "cancelled"
    finally:
        db.close()


def test_one_time_research_schedule_runs_once_and_keeps_history(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="One-time research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(minutes=5),
        ))
        stats = process_due_research(db, now=NOW)
        assert stats["executed"] == 1
        updated = get_schedule(db, "user1", schedule.id)
        assert updated.status == "completed"
        assert updated.last_brief_id
        assert len(updated.runs) == 1
        assert updated.runs[0].status == "completed"
        assert len(list_briefs(db, "user1")) == 1
        assert process_due_research(db, now=NOW)["executed"] == 0
        assert len(get_schedule(db, "user1", schedule.id).runs) == 1
    finally:
        db.close()


def test_recurring_research_schedule_collapses_missed_runs(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Recurring research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(days=2),
            interval_minutes=60,
        ))
        stats = process_due_research(db, now=NOW)
        assert stats["executed"] == 1
        updated = get_schedule(db, "user1", schedule.id)
        assert updated.status == "scheduled"
        assert updated.due_at == NOW + timedelta(minutes=60)
        assert len(updated.runs) == 1
        assert len(list_briefs(db, "user1")) == 1
    finally:
        db.close()


def test_research_schedule_failure_is_recorded(fresh_db, monkeypatch):
    monkeypatch.setattr(research_module.socket, "getaddrinfo", _public_dns)

    def _boom(*args, **kwargs):
        raise RuntimeError("service down")

    monkeypatch.setattr(research_module, "create_brief", _boom)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Failing research",
            sources=["https://example.com/article"],
            due_at=NOW,
        ))
        stats = process_due_research(db, now=NOW)
        assert stats["failed"] == 1
        updated = get_schedule(db, "user1", schedule.id)
        assert updated.status == "failed"
        assert updated.last_error
        assert updated.runs[0].status == "failed"
        assert list_briefs(db, "user1") == []
    finally:
        db.close()


def test_stale_research_claim_is_recovered_without_duplicate_runs(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Restarted research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(minutes=5),
        ))
        record = db.query(research_module.ResearchSchedule).filter(
            research_module.ResearchSchedule.id == schedule.id
        ).one()
        record.status = "running"
        record.claimed_at = NOW - timedelta(minutes=11)
        db.commit()

        stats = process_due_research(db, now=NOW)
        assert stats["reclaimed"] == 1
        assert stats["executed"] == 1
        updated = get_schedule(db, "user1", schedule.id)
        assert updated.status == "completed"
        assert len(updated.runs) == 1
    finally:
        db.close()


def test_research_schedule_update_changes_schedule_fields(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Original topic",
            sources=["https://example.com/original"],
            due_at=NOW,
        ))
        updated = update_schedule(db, "user1", schedule.id, ResearchScheduleUpdate(
            topic="Updated topic",
            sources=["https://example.com/updated"],
            due_at=NOW + timedelta(hours=1),
            interval_minutes=120,
        ))
        assert updated.topic == "Updated topic"
        assert updated.sources == ["https://example.com/updated"]
        assert updated.due_at == NOW + timedelta(hours=1)
        assert updated.interval_minutes == 120
        assert process_due_research(db, now=NOW)["executed"] == 0
        assert process_due_research(db, now=NOW + timedelta(hours=2))["executed"] == 1
        brief = list_briefs(db, "user1")[0]
        assert brief.topic == "Updated topic"
    finally:
        db.close()


def test_failed_research_schedule_retries_after_resume(fresh_db, monkeypatch):
    monkeypatch.setattr(research_module.socket, "getaddrinfo", _public_dns)
    original_create_brief = research_module.create_brief

    def _boom(*args, **kwargs):
        raise RuntimeError("service down")

    monkeypatch.setattr(research_module, "create_brief", _boom)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Retry research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(minutes=5),
        ))
        assert process_due_research(db, now=NOW)["failed"] == 1

        monkeypatch.setattr(research_module, "create_brief", original_create_brief)
        monkeypatch.setattr(research_module.requests, "get", lambda *a, **k: FakeResponse())
        resumed = update_schedule(db, "user1", schedule.id, ResearchScheduleUpdate(action="resume"))
        assert resumed.status == "scheduled"
        assert process_due_research(db, now=NOW)["executed"] == 1

        updated = get_schedule(db, "user1", schedule.id)
        assert updated.status == "completed"
        assert [run.status for run in updated.runs] == ["failed", "completed"]
        assert len(list_briefs(db, "user1")) == 1
    finally:
        db.close()


def test_two_workers_cannot_execute_same_research_schedule(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    creator = next(get_db())
    try:
        schedule = create_schedule(creator, "user1", ResearchScheduleCreate(
            topic="Concurrent research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(minutes=5),
        ))
    finally:
        creator.close()

    session_a = next(get_db())
    session_b = next(get_db())
    try:
        first = process_due_research(session_a, now=NOW)
        second = process_due_research(session_b, now=NOW)
        assert first["executed"] == 1
        assert second["executed"] == 0
    finally:
        session_a.close()
        session_b.close()

    verifier = next(get_db())
    try:
        updated = get_schedule(verifier, "user1", schedule.id)
        assert updated.status == "completed"
        assert len(updated.runs) == 1
        assert len(list_briefs(verifier, "user1")) == 1
    finally:
        verifier.close()


def test_recurring_research_schedule_survives_repeated_ticks(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        schedule = create_schedule(db, "user1", ResearchScheduleCreate(
            topic="Long-running research",
            sources=["https://example.com/article"],
            due_at=NOW - timedelta(minutes=5),
            interval_minutes=60,
        ))
        assert process_due_research(db, now=NOW)["executed"] == 1
        assert get_schedule(db, "user1", schedule.id).due_at == NOW + timedelta(minutes=60)
        assert process_due_research(db, now=NOW + timedelta(minutes=59))["executed"] == 0
        assert process_due_research(db, now=NOW + timedelta(minutes=61))["executed"] == 1
        updated = get_schedule(db, "user1", schedule.id)
        assert updated.due_at == NOW + timedelta(minutes=121)
        assert len(updated.runs) == 2
        assert len(list_briefs(db, "user1")) == 2
        assert process_due_research(db, now=NOW + timedelta(minutes=120), batch_size=1)["executed"] == 0
    finally:
        db.close()


def test_research_scheduler_batches_due_schedules_without_duplicates(fresh_db, monkeypatch):
    _mock_public_source(monkeypatch)
    db = next(get_db())
    try:
        for index in range(3):
            create_schedule(db, "user1", ResearchScheduleCreate(
                topic=f"Batched research {index}",
                sources=["https://example.com/article"],
                due_at=NOW - timedelta(minutes=5),
            ))

        assert process_due_research(db, now=NOW, batch_size=2)["executed"] == 2
        assert process_due_research(db, now=NOW, batch_size=2)["executed"] == 1
        assert process_due_research(db, now=NOW, batch_size=2)["executed"] == 0
        assert len(list_briefs(db, "user1")) == 3
        assert sum(len(item.runs) for item in list_schedules(db, "user1")) == 3
    finally:
        db.close()
