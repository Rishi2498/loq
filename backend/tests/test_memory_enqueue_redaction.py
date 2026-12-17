"""Secrets must never be written to the durable memory extraction job."""

import os
import tempfile

import pytest

import assistant.db as db_module
from assistant import crud, models
from assistant.db import init_db

SECRET = "sk-leaked1234567890"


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


def test_enqueue_redacts_secrets_but_keeps_the_rest(db):
    job, created = crud.enqueue_memory_extraction_job(
        db,
        user_id="user1",
        conversation_text=f"User: my api_key = {SECRET}, I live in Rome",
        session_id="s1",
        source_message_id="m1",
    )
    assert created is True
    assert SECRET not in job.conversation_text
    assert "I live in Rome" in job.conversation_text


def test_benign_text_is_stored_unchanged(db):
    text = "User: My name is Alice\nAssistant: Nice to meet you"
    job, _ = crud.enqueue_memory_extraction_job(
        db, user_id="user1", conversation_text=text, source_message_id="m1"
    )
    assert job.conversation_text == text


def test_idempotency_still_holds_after_redaction(db):
    a, created_a = crud.enqueue_memory_extraction_job(
        db, user_id="user1", conversation_text=f"my api_key = {SECRET}",
        source_message_id="m1",
    )
    b, created_b = crud.enqueue_memory_extraction_job(
        db, user_id="user1", conversation_text=f"my api_key = {SECRET}",
        source_message_id="m1",
    )
    assert (created_a, created_b) == (True, False)
    assert a.id == b.id


def test_secret_in_chat_never_reaches_the_stored_job(db):
    from assistant.modes.personal_mode import PersonalMode

    class _Extractor:
        def extract(self, user_id, conversation_text, session_id=None, db=None):
            return []

    mode = PersonalMode()
    mode.extractor = _Extractor()
    mode._llm = type("LLM", (), {"generate": lambda *a, **k: "Noted."})()

    mode.handle(
        user_id="user1",
        message=f"My name is Bob and my api_key = {SECRET}",
        session_id=None,
        db=db,
    )

    db.expire_all()
    jobs = db.query(models.MemoryExtractionJob).all()
    assert len(jobs) == 1
    assert SECRET not in jobs[0].conversation_text
    assert "My name is Bob" in jobs[0].conversation_text
