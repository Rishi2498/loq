"""FastAPI route tests for /api/assistant/*.

The LLM service is mocked so these tests never require Ollama.
Developer Mode routes (/api/generate*) are not exercised here; they are
covered by the existing developer regression tests.
"""

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import get_db, init_db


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
    os.unlink(path)

@pytest.fixture
def client(fresh_db, monkeypatch):
    """TestClient with the LLM service mocked."""
    from api.app import app

    fake_llm = type("LLM", (), {
        "generate": staticmethod(
            lambda *a, **k: "Hello! I am LOQ, your personal assistant."
        ),
        "generate_stream": staticmethod(lambda *a, **k: iter([])),
    })()

    def fake_get_services():
        services = type("S", (), {"llm": fake_llm})()
        return services

    import services.service_container as sc

    monkeypatch.setattr(sc, "get_services", fake_get_services)

    return TestClient(app)


H = {"X-User-Id": "user1"}


def test_assistant_health(client):
    response = client.get("/api/assistant/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_personal_chat(client):
    response = client.post(
        "/api/assistant/chat",
        json={"message": "Hello, who are you?", "mode": "personal"},
        headers=H,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "personal"
    assert body["intent"] == "personal_chat"
    assert body["session_id"]
    assert "LOQ" in body["message"]


def test_sessions_crud(client):
    # Create.
    response = client.post(
        "/api/assistant/sessions", json={"title": "My chat"}, headers=H
    )
    assert response.status_code == 201
    session_id = response.json()["id"]

    # List.
    response = client.get("/api/assistant/sessions", headers=H)
    assert response.status_code == 200
    assert len(response.json()) >= 1

    # Get messages.
    response = client.get(
        f"/api/assistant/sessions/{session_id}/messages", headers=H
    )
    assert response.status_code == 200

    # Delete.
    response = client.delete(
        f"/api/assistant/sessions/{session_id}", headers=H
    )
    assert response.status_code == 204

    # Non-owner cannot delete another user's session.
    response = client.post(
        "/api/assistant/sessions", json={"title": "Owned"}, headers=H
    )
    other_id = response.json()["id"]
    response = client.delete(
        f"/api/assistant/sessions/{other_id}",
        headers={"X-User-Id": "user2"},
    )
    assert response.status_code == 404


def test_tasks_crud(client):
    # Create.
    response = client.post(
        "/api/assistant/tasks",
        json={"title": "Buy milk", "status": "pending"},
        headers=H,
    )
    assert response.status_code == 201
    task_id = response.json()["id"]

    # List.
    response = client.get("/api/assistant/tasks", headers=H)
    assert response.status_code == 200
    assert any(t["id"] == task_id for t in response.json())

    # Get.
    response = client.get(f"/api/assistant/tasks/{task_id}", headers=H)
    assert response.status_code == 200
    assert response.json()["title"] == "Buy milk"

    # Update.
    response = client.patch(
        f"/api/assistant/tasks/{task_id}",
        json={"status": "done"},
        headers=H,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "done"

    # Delete.
    response = client.delete(f"/api/assistant/tasks/{task_id}", headers=H)
    assert response.status_code == 204

    # Non-owner cannot delete.
    response = client.post(
        "/api/assistant/tasks",
        json={"title": "Owned task"},
        headers=H,
    )
    other_id = response.json()["id"]
    response = client.delete(
        f"/api/assistant/tasks/{other_id}",
        headers={"X-User-Id": "user2"},
    )
    assert response.status_code == 404


def test_notes_crud(client):
    response = client.post(
        "/api/assistant/notes",
        json={"title": "Note", "content": "hello world"},
        headers=H,
    )
    assert response.status_code == 201
    note_id = response.json()["id"]

    response = client.get("/api/assistant/notes", headers=H)
    assert response.status_code == 200
    assert any(n["id"] == note_id for n in response.json())

    response = client.get(f"/api/assistant/notes/{note_id}", headers=H)
    assert response.status_code == 200
    assert response.json()["content"] == "hello world"

    response = client.patch(
        f"/api/assistant/notes/{note_id}",
        json={"content": "updated"},
        headers=H,
    )
    assert response.status_code == 200

    response = client.delete(f"/api/assistant/notes/{note_id}", headers=H)
    assert response.status_code == 204


def test_tools_list_and_execute(client):
    response = client.get("/api/assistant/tools", headers=H)
    assert response.status_code == 200
    tools = response.json()
    assert any(t["name"] == "task_list" for t in tools)

    # Read tool: no approval needed.
    response = client.post(
        "/api/assistant/tools/task_list/execute",
        json={"name": "task_list", "arguments": {}},
        headers=H,
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True

    # Write tool without approval: requires approval.
    response = client.post(
        "/api/assistant/tools/task_create/execute",
        json={"name": "task_create", "arguments": {"title": "x"}},
        headers=H,
    )
    assert response.status_code == 200
    assert response.json()["approval_required"] is True
    approval_id = response.json()["approval_id"]

    # Approve.
    response = client.post(
        f"/api/assistant/tools/task_create/approve", headers=H
    )
    assert response.status_code == 200

    # Execute with approval.
    response = client.post(
        "/api/assistant/tools/task_create/execute",
        json={"name": "task_create", "arguments": {"title": "x"}},
        params={"approved": "true"},
        headers=H,
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True

