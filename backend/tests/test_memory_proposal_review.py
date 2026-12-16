"""M13.5C memory proposal review API tests.

Covers:
  - Accept / reject endpoints
  - Owner isolation (one user cannot review another's proposals)
  - Idempotent repeated requests
  - Secret filtering (accepted proposals containing secrets are rejected)
  - Notification creation when proposals exist, none when they don't
"""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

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
def client(fresh_db, monkeypatch):
    from api.app import app

    class FakeLLM:
        def generate(self, *a, **k):
            return json.dumps({
                "proposals": [
                    {
                        "category": "profile",
                        "content": "Extracted fact from chat.",
                        "importance_score": 6,
                        "confidence_score": 7,
                        "reason": "User mentioned it.",
                    }
                ]
            })

        def generate_stream(self, *a, **k):
            return iter([])

    fake_services = type("S", (), {"llm": FakeLLM()})()
    monkeypatch.setattr("services.service_container.get_services", lambda: fake_services)
    return TestClient(app)


H1 = {"X-User-Id": "user1"}
H2 = {"X-User-Id": "user2"}


def _enqueue_job(db, user_id="user1", conversation_text="User: My name is Alice\nAssistant: noted"):
    job, _ = crud.enqueue_memory_extraction_job(
        db,
        user_id=user_id,
        conversation_text=conversation_text,
    )
    return job


def _create_proposals(db, user_id, job_id, proposals):
    return crud.create_memory_proposal_items(
        db,
        user_id=user_id,
        job_id=job_id,
        proposals=proposals,
    )


# ---------------------------------------------------------------------------
# List proposals
# ---------------------------------------------------------------------------

def test_list_proposals_returns_pending(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        _create_proposals(
            session,
            "user1",
            job.id,
            [{"category": "profile", "content": "User's name is Alice."}],
        )
    finally:
        session.close()

    r = client.get("/api/assistant/memories/proposals", headers=H1)
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["status"] == "pending"
    assert body[0]["content"] == "User's name is Alice."


def test_list_proposals_owner_isolated(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session, user_id="user1")
        _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "User one secret."}],
        )
        job2 = _enqueue_job(session, user_id="user2")
        _create_proposals(
            session, "user2", job2.id,
            [{"category": "profile", "content": "User two secret."}],
        )
    finally:
        session.close()

    r1 = client.get("/api/assistant/memories/proposals", headers=H1)
    r2 = client.get("/api/assistant/memories/proposals", headers=H2)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert len(r1.json()) == 1
    assert len(r2.json()) == 1
    assert r1.json()[0]["content"] == "User one secret."
    assert r2.json()[0]["content"] == "User two secret."


# ---------------------------------------------------------------------------
# Accept
# ---------------------------------------------------------------------------

def test_accept_creates_memory(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "Accepted memory fact."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/accept",
        headers=H1,
    )
    assert r.status_code == 200
    assert r.json()["content"] == "Accepted memory fact."
    assert r.json()["category"] == "profile"

    # Proposal is no longer pending.
    r = client.get("/api/assistant/memories/proposals", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 0

    # Memory exists.
    r = client.get("/api/assistant/memories", headers=H1)
    assert r.status_code == 200
    assert any(m["content"] == "Accepted memory fact." for m in r.json())


def test_accept_idempotent(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "Idempotent fact."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r1 = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/accept",
        headers=H1,
    )
    assert r1.status_code == 200
    memory_id = r1.json()["id"]

    # Re-accepting returns the same memory, no duplicate.
    r2 = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/accept",
        headers=H1,
    )
    assert r2.status_code == 200
    assert r2.json()["id"] == memory_id

    r = client.get("/api/assistant/memories", headers=H1)
    assert r.status_code == 200
    assert sum(1 for m in r.json() if m["content"] == "Idempotent fact.") == 1


def test_accept_cross_user_rejected(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session, user_id="user1")
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "User one private fact."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/accept",
        headers=H2,
    )
    assert r.status_code == 404

    # Proposal still pending for user1.
    r = client.get("/api/assistant/memories/proposals", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_accept_secret_filtered(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "My api_key = sk-leaked1234567890"}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/accept",
        headers=H1,
    )
    assert r.status_code == 404  # proposal rejected, not accepted

    # No memory created.
    r = client.get("/api/assistant/memories", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 0

    # Proposal marked rejected.
    r = client.get("/api/assistant/memories/proposals", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 0


def test_accept_nonexistent(client):
    r = client.post(
        "/api/assistant/memories/proposals/does-not-exist/accept",
        headers=H1,
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Reject
# ---------------------------------------------------------------------------

def test_reject_creates_no_memory(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "Rejected fact."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/reject",
        headers=H1,
    )
    assert r.status_code == 204

    # Proposal is no longer pending.
    r = client.get("/api/assistant/memories/proposals", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 0

    # No memory created.
    r = client.get("/api/assistant/memories", headers=H1)
    assert r.status_code == 200
    assert len(r.json()) == 0


def test_reject_idempotent(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "Reject idempotent."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r1 = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/reject",
        headers=H1,
    )
    assert r1.status_code == 204

    # Re-rejecting returns 204 (already rejected).
    r2 = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/reject",
        headers=H1,
    )
    assert r2.status_code == 204


def test_reject_cross_user_rejected(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session, user_id="user1")
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "User one to reject."}],
        )
        proposal_id = created[0].id
    finally:
        session.close()

    r = client.post(
        f"/api/assistant/memories/proposals/{proposal_id}/reject",
        headers=H2,
    )
    assert r.status_code == 404


def test_reject_nonexistent(client):
    r = client.post(
        "/api/assistant/memories/proposals/does-not-exist/reject",
        headers=H1,
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Notification timing
# ---------------------------------------------------------------------------

def test_notification_created_when_proposals_exist(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        created = _create_proposals(
            session, "user1", job.id,
            [{"category": "profile", "content": "Notify me."}],
        )
        # Notification is created by the chat path or scheduler when
        # proposals become available; simulate that here.
        from assistant.crud import create_memory_proposals_notification
        create_memory_proposals_notification(session, "user1")
        session.commit()
    finally:
        session.close()

    # Notification should exist after proposals are created.
    r = client.get("/api/assistant/notifications", headers=H1)
    assert r.status_code == 200
    notifs = [n for n in r.json() if n["type"] == "memory_proposals"]
    assert len(notifs) == 1


def test_no_notification_without_proposals(client, fresh_db, monkeypatch):
    import assistant.db as dbm
    session = next(dbm.get_db())
    try:
        job = _enqueue_job(session)
        # No proposals created.
    finally:
        session.close()

    r = client.get("/api/assistant/notifications", headers=H1)
    assert r.status_code == 200
    notifs = [n for n in r.json() if n["type"] == "memory_proposals"]
    assert len(notifs) == 0
