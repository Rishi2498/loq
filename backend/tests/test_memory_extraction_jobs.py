import os
import tempfile

import pytest

import assistant.db as db_module
from assistant import crud
from assistant.db import init_db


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
    os.unlink(path)


def _session(fresh_db):
    return db_module.get_session_local()()


def test_enqueue_memory_extraction_job_is_idempotent(fresh_db):
    db = _session(fresh_db)
    try:
        job1, created1 = crud.enqueue_memory_extraction_job(
            db,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User: My name is Rishi\nAssistant: noted",
        )
        job2, created2 = crud.enqueue_memory_extraction_job(
            db,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User:   My   name is Rishi  \nAssistant: noted",
        )
        assert created1 is True
        assert created2 is False
        assert job1.id == job2.id
        assert db.query(db_module.Base.metadata.tables["memory_extraction_jobs"]).count() == 1
    finally:
        db.close()


def test_enqueue_can_participate_in_outer_transaction(fresh_db):
    db = _session(fresh_db)
    try:
        job, created = crud.enqueue_memory_extraction_job(
            db,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User: remember this\nAssistant: ok",
            commit=False,
        )
        assert created is True
        db.rollback()
        assert crud.get_memory_extraction_job_by_request_key(db, "u1", job.request_key) is None
    finally:
        db.close()

    db2 = _session(fresh_db)
    try:
        job, created = crud.enqueue_memory_extraction_job(
            db2,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User: remember this\nAssistant: ok",
            commit=False,
        )
        assert created is True
        db2.commit()
        found = crud.get_memory_extraction_job(db2, "u1", job.id)
        assert found is not None
        assert found.status == "pending"
    finally:
        db2.close()


def test_create_memory_proposal_items_dedupes_and_does_not_create_memory(fresh_db):
    db = _session(fresh_db)
    try:
        job, _ = crud.enqueue_memory_extraction_job(
            db,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User: My name is Rishi\nAssistant: ok",
        )
        proposals = [
            {
                "category": "profile",
                "content": "User's name is Rishi.",
                "source_reference": "m1",
                "importance_score": 8,
                "confidence_score": 9,
                "reason": "name",
            },
            {
                "category": "profile",
                "content": "  User's   name   is Rishi. ",
                "source_reference": "m1",
                "importance_score": 8,
                "confidence_score": 9,
                "reason": "dup",
            },
        ]
        rows = crud.create_memory_proposal_items(
            db,
            user_id="u1",
            job_id=job.id,
            session_id="s1",
            source_message_id="m1",
            proposals=proposals,
        )
        rows2 = crud.create_memory_proposal_items(
            db,
            user_id="u1",
            job_id=job.id,
            session_id="s1",
            source_message_id="m1",
            proposals=proposals,
        )
        pending = crud.list_memory_proposal_items(db, "u1", status="pending")
        assert len(rows) == 1
        assert len(rows2) == 1
        assert len(pending) == 1
        assert pending[0].content == "User's name is Rishi."
        assert crud.list_memories(db, "u1") == []
    finally:
        db.close()


def test_memory_proposal_items_owner_scoped(fresh_db):
    db = _session(fresh_db)
    try:
        job, _ = crud.enqueue_memory_extraction_job(
            db,
            user_id="u1",
            session_id="s1",
            source_message_id="m1",
            conversation_text="User: I prefer dark mode\nAssistant: ok",
        )
        crud.create_memory_proposal_items(
            db,
            user_id="u1",
            job_id=job.id,
            proposals=[{"category": "preferences", "content": "Prefers dark mode.", "importance_score": 6, "confidence_score": 8}],
        )
        assert crud.list_memory_proposal_items(db, "u2") == []
        assert crud.get_memory_extraction_job(db, "u2", job.id) is None
    finally:
        db.close()
