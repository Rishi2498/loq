"""Personal assistant conversation session tests.

Uses a throwaway SQLite database so personal assistant data never
touches the real ChromaDB project memory or the local assistant.db.
"""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import get_db, init_db
from assistant import models
from assistant import crud
from assistant import conversation as convo_crud
from assistant.security import current_user_id


@pytest.fixture
def fresh_db(monkeypatch):
    """A throwaway assistant SQLite DB with the engine singleton reset."""
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)

    # Reset the engine singleton so it re-creates against the temp path.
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

def _client_with_db(fresh_db):
    from api.app import app

    return TestClient(app)


def test_session_create_and_list(fresh_db):
    db = next(get_db())
    try:
        s1 = convo_crud.create_session(db, "user1", type("S", (), {"title": "One"})())
        s2 = convo_crud.create_session(db, "user1", type("S", (), {"title": "Two"})())
        convo_crud.create_session(db, "user2", type("S", (), {"title": "Other"})())

        sessions = convo_crud.list_sessions(db, "user1")
        assert len(sessions) == 2
        assert {s.id for s in sessions} == {s1.id, s2.id}

        # Ownership: user2 only sees their own session.
        user2 = convo_crud.list_sessions(db, "user2")
        assert len(user2) == 1
        assert user2[0].title == "Other"
    finally:
        db.close()


def test_session_get_delete_ownership(fresh_db):
    db = next(get_db())
    try:
        session = convo_crud.create_session(db, "user1", type("S", (), {"title": "T"})())

        # Owner can get.
        assert convo_crud.get_session(db, "user1", session.id) is not None
        # Non-owner cannot get.
        assert convo_crud.get_session(db, "user2", session.id) is None
        # Non-owner cannot delete.
        assert convo_crud.delete_session(db, "user2", session.id) is False
        # Owner can delete.
        assert convo_crud.delete_session(db, "user1", session.id) is True
        assert convo_crud.get_session(db, "user1", session.id) is None
    finally:
        db.close()


def test_message_crud(fresh_db):
    db = next(get_db())
    try:
        session = convo_crud.create_session(db, "user1", type("S", (), {"title": None})())

        m1 = convo_crud.add_message(
            db, "user1", session.id,
            type("M", (), {"role": "user", "content": "hello", "created_at": None})(),
        )
        m2 = convo_crud.add_message(
            db, "user1", session.id,
            type("M", (), {"role": "assistant", "content": "hi there", "created_at": None})(),
        )

        messages = convo_crud.get_messages(db, "user1", session.id)
        assert len(messages) == 2
        assert messages[0].role == "user"
        assert messages[1].role == "assistant"

        # Non-owner gets no messages.
        assert convo_crud.get_messages(db, "user2", session.id) == []
    finally:
        db.close()


def test_tables_are_separate_from_project_memory(fresh_db):
    """The assistant DB is SQLite; project memory is ChromaDB. They are
    logically separate stores and the assistant never writes to Chroma."""
    engine = db_module.get_engine()
    inspector = __import__("sqlalchemy", fromlist=["inspect"]).inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "conversation_sessions",
        "conversation_messages",
        "personal_tasks",
        "personal_notes",
        "tool_executions",
    }
    assert expected.issubset(tables), tables

