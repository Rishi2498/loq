"""FastAPI route tests for reminders and notifications (Phase 4A)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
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
    monkeypatch.setattr(
        db_module.settings, "ASSISTANT_OWNER_IDS", "dev-user,user1"
    )
    init_db()
    yield path
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    db_module._engine = None
    db_module._SessionLocal = None
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def client(fresh_db, monkeypatch):
    from api.app import app

    fake_llm = type("LLM", (), {
        "generate": staticmethod(
            lambda *a, **k: "Hello! I am LOQ, your personal assistant."
        ),
        "generate_stream": staticmethod(lambda *a, **k: iter([])),
    })()

    def fake_get_services():
        return type("S", (), {"llm": fake_llm})()

    import services.service_container as sc

    monkeypatch.setattr(sc, "get_services", fake_get_services)
    return TestClient(app)


H = {"X-User-Id": "user1"}

FUTURE = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
PAST = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()


def _create(client, **overrides):
    payload = {"title": "Call the client", "due_at": FUTURE}
    payload.update(overrides)
    return client.post("/api/assistant/reminders", json=payload, headers=H)


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

def test_create_reminder(client):
    response = _create(client)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Call the client"
    assert body["status"] == "scheduled"
    assert body["timezone"] == "Asia/Kolkata"
    assert body["user_id"] == "user1"


def test_create_reminder_naive_time_uses_default_timezone(client):
    response = _create(client, due_at="2026-11-13T10:00:00")
    assert response.status_code == 201


def test_create_reminder_past_time_rejected(client):
    response = _create(client, due_at=PAST)
    assert response.status_code == 400
    assert "future" in response.json()["detail"]


def test_create_reminder_missing_due_at_rejected(client):
    response = client.post(
        "/api/assistant/reminders", json={"title": "x"}, headers=H
    )
    assert response.status_code == 422


def test_create_reminder_unknown_timezone_rejected(client):
    response = _create(client, due_at="2026-11-13T10:00:00", timezone="Nowhere/None")
    assert response.status_code == 400


def test_create_reminder_missing_title_rejected(client):
    response = client.post(
        "/api/assistant/reminders", json={"due_at": FUTURE}, headers=H
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# List / get / actions
# ---------------------------------------------------------------------------

def test_list_reminders_owned_only(client):
    _create(client, title="mine")
    client.post(
        "/api/assistant/reminders",
        json={"title": "theirs", "due_at": FUTURE},
        headers={"X-User-Id": "user2"},
    )
    listed = client.get("/api/assistant/reminders", headers=H).json()
    assert [r["title"] for r in listed] == ["mine"]


def test_get_update_actions_and_404(client):
    created = _create(client).json()
    reminder_id = created["id"]

    got = client.get(f"/api/assistant/reminders/{reminder_id}", headers=H)
    assert got.status_code == 200
    assert got.json()["id"] == reminder_id

    snoozed = client.post(
        f"/api/assistant/reminders/{reminder_id}/snooze",
        json={"minutes": 30}, headers=H,
    )
    assert snoozed.status_code == 200
    assert snoozed.json()["status"] == "snoozed"

    completed = client.post(
        f"/api/assistant/reminders/{reminder_id}/complete", headers=H
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    missing = client.get("/api/assistant/reminders/nope", headers=H)
    assert missing.status_code == 404


def test_ownership_isolation_on_actions(client):
    created = _create(client).json()
    reminder_id = created["id"]

    foreign = client.post(
        f"/api/assistant/reminders/{reminder_id}/cancel",
        headers={"X-User-Id": "user2"},
    )
    assert foreign.status_code == 404

    still_there = client.get(f"/api/assistant/reminders/{reminder_id}", headers=H)
    assert still_there.json()["status"] == "scheduled"


def test_snooze_validation(client):
    created = _create(client).json()
    reminder_id = created["id"]
    bad = client.post(
        f"/api/assistant/reminders/{reminder_id}/snooze",
        json={"minutes": 0}, headers=H,
    )
    assert bad.status_code == 422
    huge = client.post(
        f"/api/assistant/reminders/{reminder_id}/snooze",
        json={"minutes": 999999}, headers=H,
    )
    assert huge.status_code == 422


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

def test_notifications_listed_and_marked_read(client):
    created = _create(client).json()

    # Simulate the scheduler delivering the due cycle.
    from assistant import crud
    db = next(db_module.get_db())
    try:
        crud.create_notification(
            db, "user1",
            title=created["title"],
            body="Due now",
            reminder_id=created["id"],
            due_at=datetime.now(timezone.utc),
        )
        db.commit()
    finally:
        db.close()

    listed = client.get("/api/assistant/notifications", headers=H).json()
    assert len(listed) == 1
    assert listed[0]["reminder_id"] == created["id"]
    assert listed[0]["read_at"] is None

    read = client.post(
        f"/api/assistant/notifications/{listed[0]['id']}/read", headers=H
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    unread = client.get(
        "/api/assistant/notifications", params={"unread_only": True}, headers=H
    ).json()
    assert unread == []


def test_notifications_ownership_isolation(client):
    created = _create(client).json()
    from assistant import crud
    db = next(db_module.get_db())
    try:
        crud.create_notification(
            db, "user1", title="mine", reminder_id=created["id"],
            due_at=datetime.now(timezone.utc),
        )
        db.commit()
    finally:
        db.close()
    theirs = client.get(
        "/api/assistant/notifications", headers={"X-User-Id": "user2"}
    ).json()
    assert theirs == []
