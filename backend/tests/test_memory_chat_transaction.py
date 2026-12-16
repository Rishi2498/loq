"""M13.5C chat transaction atomicity tests.

Covers:
  - Assistant reply + memory extraction job enqueue atomically (both or neither)
  - Rollback when enqueue fails
  - Rollback when notification creation fails
  - Assistant reply and job cannot become inconsistent
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

import assistant.db as db_module
from assistant import crud, models
from assistant.db import init_db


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


class _FakeExtractor:
    def __init__(self, proposals=None):
        self.proposals = proposals or []
        self.calls = []

    def extract(self, user_id, conversation_text, session_id=None, db=None):
        self.calls.append((user_id, conversation_text, session_id))
        return self.proposals


def _make_personal_mode(db, extractor):
    from assistant.modes.personal_mode import PersonalMode

    mode = PersonalMode()
    mode.extractor = extractor
    # Stub LLM to return a fixed reply.
    mode._llm = type("LLM", (), {"generate": lambda *a, **k: "Assistant reply."})()
    return mode


# ---------------------------------------------------------------------------
# Atomicity: reply + job committed together
# ---------------------------------------------------------------------------

def test_reply_and_job_committed_atomically(db, monkeypatch):
    extractor = _FakeExtractor(proposals=[])
    mode = _make_personal_mode(db, extractor)

    # Monkeypatch extractor to avoid LLM calls.
    result = mode.handle(
        user_id="user1",
        message="My name is Bob.",
        session_id=None,
        db=db,
    )

    assert result["message"] == "Assistant reply."
    assert result["session_id"] is not None

    # Assistant message persisted.
    messages = db.query(models.ConversationMessage).all()
    assert len(messages) == 2  # user + assistant
    assert messages[1].role == "assistant"
    assert messages[1].content == "Assistant reply."

    # Job enqueued.
    jobs = db.query(models.MemoryExtractionJob).all()
    assert len(jobs) == 1
    assert jobs[0].user_id == "user1"
    assert jobs[0].status == "pending"
    assert "Assistant reply." in jobs[0].conversation_text


# ---------------------------------------------------------------------------
# Rollback when enqueue fails
# ---------------------------------------------------------------------------

def test_enqueue_failure_rolls_back_reply(db, monkeypatch):
    import assistant.modes.personal_mode as pm_module

    extractor = _FakeExtractor(proposals=[])
    mode = _make_personal_mode(db, extractor)

    def boom(*args, **kwargs):
        raise IntegrityError("duplicate", None, None)

    monkeypatch.setattr(
        pm_module, "enqueue_memory_extraction_job", boom
    )

    # Enqueue failure propagates out of handle().
    with pytest.raises(IntegrityError):
        mode.handle(
            user_id="user1",
            message="My name is Bob.",
            session_id=None,
            db=db,
        )

    # Session is rolled back: no assistant message, no job persisted.
    # The user message was committed earlier by convo_crud.add_message.
    messages = db.query(models.ConversationMessage).all()
    assert len(messages) == 1
    assert messages[0].role == "user"
    jobs = db.query(models.MemoryExtractionJob).all()
    assert len(jobs) == 0


# ---------------------------------------------------------------------------
# Rollback when notification creation fails
# ---------------------------------------------------------------------------

def test_notification_failure_does_not_lose_reply_and_job(db, monkeypatch):
    import assistant.modes.personal_mode as pm_module

    extractor = _FakeExtractor(
        proposals=[SimpleNamespace(
            category="profile",
            content="Notify me.",
            source_reference=None,
            importance_score=5,
            confidence_score=5,
            reason=None,
        )]
    )
    mode = _make_personal_mode(db, extractor)

    def boom(*args, **kwargs):
        raise IntegrityError("duplicate", None, None)

    monkeypatch.setattr(
        pm_module, "create_memory_proposals_notification", boom
    )

    # Notification failure propagates out of handle(),
    # but reply + job were already committed.
    with pytest.raises(IntegrityError):
        mode.handle(
            user_id="user1",
            message="My name is Bob.",
            session_id=None,
            db=db,
        )

    # Reply and job are committed (first db.commit() succeeded).
    messages = db.query(models.ConversationMessage).all()
    assert len(messages) == 2
    assert messages[1].content == "Assistant reply."

    jobs = db.query(models.MemoryExtractionJob).all()
    assert len(jobs) == 1
    assert jobs[0].status == "pending"


# ---------------------------------------------------------------------------
# Zero proposals: no notification created
# ---------------------------------------------------------------------------

def test_zero_proposals_no_notification(db, monkeypatch):
    extractor = _FakeExtractor(proposals=[])
    mode = _make_personal_mode(db, extractor)

    mode.handle(
        user_id="user1",
        message="Hello.",
        session_id=None,
        db=db,
    )

    # Reply and job persisted.
    assert db.query(models.ConversationMessage).count() == 2
    assert db.query(models.MemoryExtractionJob).count() == 1

    # No notification (no proposals).
    notifs = (
        db.query(models.Notification)
        .filter_by(type="memory_proposals")
        .all()
    )
    assert len(notifs) == 0


# ---------------------------------------------------------------------------
# Proposals exist: notification created
# ---------------------------------------------------------------------------

def test_proposals_exist_notification_created(db, monkeypatch):
    extractor = _FakeExtractor(
        proposals=[SimpleNamespace(
            category="profile",
            content="User's name is Bob.",
            source_reference=None,
            importance_score=6,
            confidence_score=7,
            reason="name",
        )]
    )
    mode = _make_personal_mode(db, extractor)

    mode.handle(
        user_id="user1",
        message="My name is Bob.",
        session_id=None,
        db=db,
    )

    notifs = (
        db.query(models.Notification)
        .filter_by(type="memory_proposals")
        .all()
    )
    assert len(notifs) == 1
    assert notifs[0].user_id == "user1"
