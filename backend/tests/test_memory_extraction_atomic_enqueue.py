"""M13.5 atomic assistant-message persistence + memory-job enqueue.

PersonalMode must persist the assistant reply and enqueue the extraction job
in ONE transaction, must not run extraction synchronously, and must never
store raw secrets in the durable job.
"""

import os
import tempfile

import pytest

import assistant.db as db_module
from assistant import conversation as convo_crud
from assistant import crud, models
from assistant.db import init_db
from assistant.modes.personal_mode import PersonalMode

WORTHY = "My name is Alice and I live in Paris."


class _FakeLLM:
    def __init__(self):
        self.calls = []

    def generate(self, *args, **kwargs):
        self.calls.append(kwargs)
        return "Nice to meet you!"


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


@pytest.fixture
def llm(monkeypatch):
    fake = _FakeLLM()
    services = type("S", (), {"llm": fake})()
    monkeypatch.setattr("assistant.modes.personal_mode.get_services", lambda: services)
    monkeypatch.setattr("assistant.memory.extraction.get_services", lambda: services)
    return fake


def _messages(db):
    db.expire_all()
    return db.query(models.ConversationMessage).all()


def _jobs(db):
    db.expire_all()
    return db.query(models.MemoryExtractionJob).all()


def test_reply_and_job_are_persisted_together(db, llm):
    result = PersonalMode().handle("user1", WORTHY, None, db)

    messages = _messages(db)
    assistant_messages = [m for m in messages if m.role == "assistant"]
    assert len(assistant_messages) == 1
    assert assistant_messages[0].content == "Nice to meet you!"

    jobs = _jobs(db)
    assert len(jobs) == 1
    job = jobs[0]
    assert job.user_id == "user1"
    assert job.status == "pending"
    assert job.session_id == result["session_id"]
    assert job.source_message_id == assistant_messages[0].id
    assert WORTHY in job.conversation_text

    assert result["memory_extraction"] == "queued"
    assert result["memory_proposals"] == []


def test_chat_makes_one_llm_call_and_runs_no_synchronous_extraction(db, llm):
    PersonalMode().handle("user1", WORTHY, None, db)

    # Only the chat reply. The extraction LLM call moved to the scheduler.
    assert len(llm.calls) == 1
    assert db.query(models.MemoryProposalItem).count() == 0
    assert db.query(models.PersonalMemory).count() == 0


def test_trivial_chat_enqueues_nothing(db, llm):
    result = PersonalMode().handle("user1", "hello there!!", None, db)

    assert sorted(m.role for m in _messages(db)) == ["assistant", "user"]
    assert _jobs(db) == []
    assert result["memory_extraction"] == "skipped"


def test_assistant_boilerplate_does_not_make_a_chat_memory_worthy(db, monkeypatch):
    """The reply says "I'm ..." but the USER's words hold nothing durable."""

    class Chatty(_FakeLLM):
        def generate(self, *args, **kwargs):
            super().generate(*args, **kwargs)
            return "I'm happy to help with whatever you need today!"

    services = type("S", (), {"llm": Chatty()})()
    monkeypatch.setattr("assistant.modes.personal_mode.get_services", lambda: services)

    PersonalMode().handle("user1", "what time is it in Tokyo?", None, db)
    assert _jobs(db) == []


def test_enqueue_failure_rolls_back_the_assistant_message(db, llm, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("queue write failed")

    monkeypatch.setattr(crud, "enqueue_memory_extraction_job", boom)

    with pytest.raises(RuntimeError, match="queue write failed"):
        PersonalMode().handle("user1", WORTHY, None, db)

    # Neither half survived: no assistant reply, no job. (The user's own
    # message was committed earlier, before the LLM call, and remains.)
    assert sorted(m.role for m in _messages(db)) == ["user"]
    assert _jobs(db) == []


def test_message_persistence_failure_enqueues_no_job(db, llm, monkeypatch):
    real_add = convo_crud.add_message

    def failing_for_assistant(db_, user_id, session_id, data, commit=True):
        if data.role == "assistant":
            raise RuntimeError("message write failed")
        return real_add(db_, user_id, session_id, data, commit=commit)

    monkeypatch.setattr(convo_crud, "add_message", failing_for_assistant)

    with pytest.raises(RuntimeError, match="message write failed"):
        PersonalMode().handle("user1", WORTHY, None, db)

    assert _jobs(db) == []


def test_add_message_commit_false_does_not_commit(db):
    session = convo_crud.create_session(
        db, "user1", type("SC", (), {"title": None})()
    )
    convo_crud.add_message(
        db,
        "user1",
        session.id,
        type("MC", (), {"role": "user", "content": "x", "created_at": None})(),
        commit=False,
    )
    db.rollback()
    assert _messages(db) == []


def test_add_message_default_still_commits(db):
    session = convo_crud.create_session(
        db, "user1", type("SC", (), {"title": None})()
    )
    convo_crud.add_message(
        db,
        "user1",
        session.id,
        type("MC", (), {"role": "user", "content": "x", "created_at": None})(),
    )
    db.rollback()
    assert len(_messages(db)) == 1


def test_secret_is_never_stored_in_the_durable_job(db, llm):
    secret = "sk-leaked1234567890"
    PersonalMode().handle(
        "user1", f"My name is Alice and my api_key = {secret}", None, db
    )

    jobs = _jobs(db)
    assert len(jobs) == 1
    assert secret not in jobs[0].conversation_text
    assert "My name is Alice" in jobs[0].conversation_text


def test_enqueue_redacts_secrets_at_the_crud_boundary(db):
    secret = "sk-leaked1234567890"
    job, created = crud.enqueue_memory_extraction_job(
        db,
        user_id="user1",
        conversation_text=f"User: my api_key = {secret}, I live in Rome",
        session_id="s1",
        source_message_id="m1",
    )
    assert created is True
    assert secret not in job.conversation_text
    assert "I live in Rome" in job.conversation_text


def test_two_users_get_separate_jobs_and_sessions(db, llm):
    PersonalMode().handle("user1", WORTHY, None, db)
    PersonalMode().handle("user2", WORTHY, None, db)

    jobs = _jobs(db)
    assert sorted(j.user_id for j in jobs) == ["user1", "user2"]
    assert len({j.session_id for j in jobs}) == 2
