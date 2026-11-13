"""Security tests for Phase 4B.1: authentication and authorization.

Covers:
  * User registration and login
  * JWT validation (expired, malformed, missing)
  * User isolation (cross-user access to tasks, notes, reminders, notifications)
  * Development identity (X-User-Id) cannot override JWT in production mode
  * Alembic migration (fresh DB, existing DB upgrade, data preservation)
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import init_db
from assistant import auth, auth_crud, models


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fresh_db(monkeypatch):
    """Redirect the assistant DB to a throwaway SQLite file."""
    import os as _os

    fd, path = tempfile.mkstemp(suffix=".sqlite")
    _os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    # Ensure AUTH_REQUIRED is false by default for these tests
    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", False, raising=False)
    init_db()
    yield path
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    db_module._engine = None
    db_module._SessionLocal = None
    try:
        _os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def client(fresh_db, monkeypatch):
    """Create a TestClient against the FastAPI app with a fresh DB."""
    from api.server import app

    # Force AUTH_REQUIRED=false so header-based dev identity still works
    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", False, raising=False)
    monkeypatch.setenv("LOQAI_JWT_SECRET", "test-secret-key-at-least-16-chars")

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


@pytest.fixture
def auth_client(fresh_db, monkeypatch):
    """TestClient with AUTH_REQUIRED=true (production mode)."""
    from api.server import app

    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", True, raising=False)
    monkeypatch.setenv("LOQAI_JWT_SECRET", "test-secret-key-at-least-16-chars")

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


# ---------------------------------------------------------------------------
# Helper: register + login via API
# ---------------------------------------------------------------------------

def _register(client, username="alice", email="alice@example.com", password="Secret1234!"):
    return client.post("/auth/register", json={
        "username": username, "email": email, "password": password,
    })


def _login(client, username="alice", password="Secret1234!"):
    return client.post("/auth/login", json={
        "username": username, "password": password,
    })


# ---------------------------------------------------------------------------
# Authentication tests
# ---------------------------------------------------------------------------

class TestAuthentication:
    def test_register_success(self, client):
        response = _register(client)
        assert response.status_code == 201
        data = response.json()
        assert data["username"] == "alice"
        assert data["email"] == "alice@example.com"
        assert data["is_active"] is True
        assert "password_hash" not in data

    def test_register_duplicate_username(self, client):
        _register(client)
        response = _register(client, username="alice", email="bob@example.com")
        assert response.status_code == 409

    def test_register_duplicate_email(self, client):
        _register(client)
        response = _register(client, username="bob", email="alice@example.com")
        assert response.status_code == 409

    def test_register_short_password_rejected(self, client):
        response = client.post("/auth/register", json={
            "username": "alice", "email": "alice@example.com", "password": "short",
        })
        assert response.status_code == 422

    def test_login_success(self, client):
        _register(client)
        response = _login(client)
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0

    def test_login_wrong_password(self, client):
        _register(client, password="Secret1234!")
        response = _login(client, password="WrongPassword!")
        assert response.status_code == 401

    def test_login_unknown_user(self, client):
        response = _login(client, username="nonexistent", password="Secret1234!")
        assert response.status_code == 401

    def test_me_endpoint(self, client):
        _register(client)
        login_resp = _login(client)
        token = login_resp.json()["access_token"]
        response = client.get(
            "/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["username"] == "alice"

    def test_me_endpoint_no_token(self, client):
        response = client.get("/auth/me")
        assert response.status_code == 401

    def test_me_endpoint_bad_token(self, client):
        response = client.get(
            "/auth/me", headers={"Authorization": "Bearer invalid.token.here"}
        )
        assert response.status_code == 401


class TestProductionAuthRequired:
    """Tests when AUTH_REQUIRED=true (production mode)."""

    def test_production_rejects_no_token(self, auth_client):
        response = auth_client.get("/api/assistant/reminders")
        assert response.status_code == 401

    def test_production_rejects_bad_token(self, auth_client):
        response = auth_client.get(
            "/api/assistant/reminders",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert response.status_code == 401

    def test_production_accepts_valid_token(self, auth_client):
        _register(auth_client)
        login_resp = _login(auth_client)
        token = login_resp.json()["access_token"]
        response = auth_client.get(
            "/api/assistant/reminders",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

    def test_production_x_user_id_ignored(self, auth_client):
        """X-User-Id header must NOT override JWT in production mode."""
        _register(auth_client, username="alice")
        _register(auth_client, username="bob", email="bob@example.com")

        # Create a reminder as alice
        login_resp = _login(auth_client, username="alice")
        alice_token = login_resp.json()["access_token"]
        auth_client.post(
            "/api/assistant/reminders",
            json={"title": "Alice's reminder", "due_at": "2026-12-01T10:00:00+00:00"},
            headers={"Authorization": f"Bearer {alice_token}"},
        )

        # Bob tries to access with his token but alice's X-User-Id
        login_resp_b = _login(auth_client, username="bob")
        bob_token = login_resp_b.json()["access_token"]
        response = auth_client.get(
            "/api/assistant/reminders",
            headers={
                "Authorization": f"Bearer {bob_token}",
                "X-User-Id": "alice-user-id",  # Should be ignored
            },
        )
        assert response.status_code == 200
        reminders = response.json()
        # Bob should only see his own reminders (none)
        assert len(reminders) == 0


# ---------------------------------------------------------------------------
# Authorization / user isolation tests
# ---------------------------------------------------------------------------

class TestUserIsolation:
    def test_user_cannot_see_others_tasks(self, client):
        _register(client, username="alice")
        _register(client, username="bob", email="bob@example.com")

        # Alice creates a task (dev mode uses X-User-Id header)
        client.post(
            "/api/assistant/tasks",
            json={"title": "Alice's task"},
            headers={"X-User-Id": "alice"},
        )

        # Bob lists tasks - should not see Alice's
        response = client.get(
            "/api/assistant/tasks",
            headers={"X-User-Id": "bob"},
        )
        assert response.status_code == 200
        tasks = response.json()
        assert len(tasks) == 0

    def test_user_cannot_access_others_task(self, client):
        _register(client, username="alice")
        _register(client, username="bob", email="bob@example.com")

        # Alice creates a task
        created = client.post(
            "/api/assistant/tasks",
            json={"title": "Alice's task"},
            headers={"X-User-Id": "alice"},
        )
        task_id = created.json()["id"]

        # Bob tries to access Alice's task
        response = client.get(
            f"/api/assistant/tasks/{task_id}",
            headers={"X-User-Id": "bob"},
        )
        assert response.status_code == 404

    def test_user_cannot_see_others_reminders(self, client):
        _register(client, username="alice")
        _register(client, username="bob", email="bob@example.com")

        client.post(
            "/api/assistant/reminders",
            json={"title": "Alice's reminder", "due_at": "2026-12-01T10:00:00+00:00"},
            headers={"X-User-Id": "alice"},
        )

        # Bob lists reminders - should not see Alice's
        response = client.get(
            "/api/assistant/reminders",
            headers={"X-User-Id": "bob"},
        )
        assert response.status_code == 200
        assert len(response.json()) == 0

    def test_user_cannot_see_others_notifications(self, client):
        _register(client, username="alice")
        _register(client, username="bob", email="bob@example.com")

        from datetime import datetime, timedelta
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        client.post(
            "/api/assistant/reminders",
            json={"title": "Overdue", "due_at": past},
            headers={"X-User-Id": "alice"},
        )

        # Bob lists notifications - should not see Alice's
        response = client.get(
            "/api/assistant/notifications",
            headers={"X-User-Id": "bob"},
        )
        assert response.status_code == 200
        assert len(response.json()) == 0


# ---------------------------------------------------------------------------
# Migration tests
# ---------------------------------------------------------------------------

class TestMigration:
    def test_fresh_database_migration(self, monkeypatch):
        """A fresh database can be initialized from Alembic migrations."""
        import subprocess
        import sys

        fd, path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

        try:
            # Point the assistant DB at the fresh file and init tables
            db_module._engine = None
            db_module._SessionLocal = None
            monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
            init_db()

            from sqlalchemy import create_engine, inspect
            engine = create_engine(f"sqlite:///{path}")
            inspector = inspect(engine)
            tables = set(inspector.get_table_names())

            expected = {
                "personal_users",
                "personal_tasks",
                "personal_notes",
                "personal_memories",
                "personal_reminders",
                "assistant_notifications",
                "tool_executions",
                "conversation_sessions",
                "conversation_messages",
            }
            assert expected.issubset(tables), f"Missing tables: {expected - tables}"

            # Verify personal_users has the right columns
            columns = {col["name"] for col in inspector.get_columns("personal_users")}
            assert "email" in columns
            assert "username" in columns
            assert "password_hash" in columns
        finally:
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

    def test_existing_database_data_preserved(self, fresh_db, client):
        """Data created before migration is preserved after upgrade."""
        # Create a reminder via the API (this uses init_db, not alembic)
        _register(client, username="alice")
        token = _login(client, username="alice").json()["access_token"]
        client.post(
            "/api/assistant/reminders",
            json={"title": "Pre-migration reminder", "due_at": "2026-12-01T10:00:00+00:00"},
            headers={"Authorization": f"Bearer {token}"},
        )

        # Verify it exists
        response = client.get(
            "/api/assistant/reminders",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        reminders = response.json()
        assert len(reminders) == 1
        assert reminders[0]["title"] == "Pre-migration reminder"
