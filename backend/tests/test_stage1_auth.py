"""
Stage 1 regression tests: authentication and ownership for
``/api/generate`` and ``/api/generate-stream``.

Covers:
  * 401 when unauthenticated (no token / invalid token, production mode)
  * 403 when the caller does not own the target project
  * Authenticated access succeeds when the caller owns the project
  * Bearer token is the source of identity; X-User-Id cannot override JWT
    in production mode.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import init_db
from assistant import auth, auth_crud
from assistant import auth as auth_module
from services.project_registry import get_registry, reset_registry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def auth_secret(monkeypatch):
    monkeypatch.setenv("LOQAI_JWT_SECRET", "stage1-test-secret-at-least-16-chars")


@pytest.fixture
def fresh_db(monkeypatch, auth_secret):
    """Redirect the assistant DB to a throwaway SQLite file."""
    import os as _os

    import tempfile as _tempfile
    fd, path = _tempfile.mkstemp(suffix=".sqlite")
    _os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path, raising=False)
    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", True, raising=False)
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
    """TestClient against the FastAPI app in production auth mode."""
    from api.server import app

    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", True, raising=False)
    monkeypatch.setenv("LOQAI_JWT_SECRET", "stage1-test-secret-at-least-16-chars")

    fake_llm = type(
        "LLM",
        (),
        {
            "generate": staticmethod(lambda *a, **k: "hi"),
            "generate_stream": staticmethod(lambda *a, **k: iter([])),
        },
    )

    def fake_get_services():
        return type("S", (), {"llm": fake_llm})()

    import services.service_container as sc

    monkeypatch.setattr(sc, "get_services", fake_get_services)

    # Fresh registry for ownership tests.
    reset_registry()

    return TestClient(app)


def _register(client, username, email):
    return client.post("/auth/register", json={
        "username": username, "email": email, "password": "Secret1234!",
    })


def _login(client, username):
    return client.post("/auth/login", json={
        "username": username, "password": "Secret1234!",
    })


def _token(client, username):
    _register(client, username, f"{username}@example.com")
    return _login(client, username).json()["access_token"]


def _sub(client, username):
    """Return the JWT ``sub`` claim (the user's database id) for ``username``."""
    token = _token(client, username)
    payload = auth_module.decode_access_token(token)
    return payload["sub"]


# ---------------------------------------------------------------------------
# 401: unauthenticated
# ---------------------------------------------------------------------------

def test_generate_401_without_token(client):
    response = client.post("/api/generate", json={"prompt": "build a thing"})
    assert response.status_code == 401


def test_generate_stream_401_without_token(client):
    response = client.post("/api/generate-stream", json={"prompt": "build a thing"})
    assert response.status_code == 401


def test_generate_401_with_bad_token(client):
    response = client.post(
        "/api/generate",
        json={"prompt": "build a thing"},
        headers={"Authorization": "Bearer invalid.token.here"},
    )
    assert response.status_code == 401


def test_generate_stream_401_with_bad_token(client):
    response = client.post(
        "/api/generate-stream",
        json={"prompt": "build a thing"},
        headers={"Authorization": "Bearer invalid.token.here"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# 403: ownership isolation
# ---------------------------------------------------------------------------

def _registry_with_owned_project(owner_id, project_id="proj-alice"):
    """Register a workspace project owned by ``owner_id`` and return it."""
    reset_registry()
    registry = get_registry()
    from pathlib import Path
    from config.settings import settings
    workspace = Path(settings.WORKSPACE) / project_id
    workspace.mkdir(parents=True, exist_ok=True)
    registry.register(
        project_id,
        workspace,
        owner_id=owner_id,
        name=f"{owner_id}'s project",
    )
    return registry, project_id, workspace


def test_generate_403_when_not_project_owner(client, monkeypatch):
    """Bob (valid token) may not generate against Alice's project."""
    alice_sub = _sub(client, "alice")
    registry, project_id, _workspace = _registry_with_owned_project(alice_sub)

    bob_token = _token(client, "bob")

    response = client.post(
        "/api/generate",
        json={"prompt": "edit it", "project_id": project_id},
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert response.status_code == 403, response.text


def test_generate_stream_403_when_not_project_owner(client, monkeypatch):
    alice_sub = _sub(client, "alice")
    registry, project_id, _workspace = _registry_with_owned_project(alice_sub)

    bob_token = _token(client, "bob")

    response = client.post(
        "/api/generate-stream",
        json={"prompt": "build a python application", "project_id": project_id},
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert response.status_code == 403, response.text


def test_generate_403_x_user_id_cannot_bypass_ownership(client, monkeypatch):
    """Even with X-User-Id=alice, Bob's JWT makes him Bob -> 403."""
    alice_sub = _sub(client, "alice")
    registry, project_id, _workspace = _registry_with_owned_project(alice_sub)

    bob_token = _token(client, "bob")

    response = client.post(
        "/api/generate",
        json={"prompt": "edit it", "project_id": project_id},
        headers={
            "Authorization": f"Bearer {bob_token}",
            "X-User-Id": "alice",
        },
    )
    assert response.status_code == 403, response.text


# ---------------------------------------------------------------------------
# Authenticated access succeeds for an owned project (401/403 gate only)
# ---------------------------------------------------------------------------

def _mock_controller_execute(monkeypatch):
    """Replace the controller so generation returns a fake completed state."""
    from models.agent_state import AgentState

    state = AgentState()
    state.status = "workflow_completed"
    state.execution_success = True
    state.generated_files = ["main.py"]
    state.metadata = {"workspace": "/tmp/x", "project_id": "proj", "mode": "create"}

    mock_controller = MagicMock()
    mock_controller.execute.return_value = state
    return mock_controller


def test_generate_authenticated_owned_project_proceeds(client, monkeypatch):
    """Alice's valid token against her own project is not rejected at the gate."""
    alice_sub = _sub(client, "alice")
    registry, project_id, workspace = _registry_with_owned_project(alice_sub)
    alice_token = _token(client, "alice")

    mock_controller = _mock_controller_execute(monkeypatch)
    import api.dependencies as deps
    monkeypatch.setattr(deps, "controller", mock_controller, raising=False)

    response = client.post(
        "/api/generate",
        json={"prompt": "build it", "project_id": project_id},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    # The gate passes (not 401/403); the mocked controller drives the body.
    assert response.status_code != 401
    assert response.status_code != 403


# ---------------------------------------------------------------------------
# Milestone 5: active-user JWT validation & status/legacy route protection
# ---------------------------------------------------------------------------

def test_generate_401_for_expired_or_nonexistent_or_inactive_user(client):
    from datetime import timedelta

    alice_sub = _sub(client, "alice")

    expired = auth_module.create_access_token(
        subject=alice_sub, expires_delta=timedelta(seconds=-10)
    )
    assert client.post(
        "/api/generate",
        json={"prompt": "build"},
        headers={"Authorization": f"Bearer {expired}"},
    ).status_code == 401

    ghost = auth_module.create_access_token(subject="nonexistent-user-id")
    assert client.post(
        "/api/generate",
        json={"prompt": "build"},
        headers={"Authorization": f"Bearer {ghost}"},
    ).status_code == 401

    db = next(db_module.get_db())
    try:
        user = auth_crud.get_user(db, alice_sub)
        assert user is not None
        user.is_active = 0
        db.commit()
    finally:
        db.close()

    fresh_for_inactive = auth_module.create_access_token(subject=alice_sub)
    assert client.post(
        "/api/generate",
        json={"prompt": "build"},
        headers={"Authorization": f"Bearer {fresh_for_inactive}"},
    ).status_code == 401


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/status"),
        ("get", "/api/metrics"),
        ("get", "/api/events"),
        ("post", "/api/review"),
        ("post", "/api/fix"),
        ("post", "/api/run"),
    ],
)
def test_operational_and_legacy_routes_require_jwt_in_remote_mode(
    client, monkeypatch, method, path
):
    import api.dependencies as deps

    fake_engine = MagicMock()
    fake_engine.summary.return_value = {"agents": [], "count": 0}
    fake_engine.get_metrics.return_value = {}
    fake_engine.get_events.return_value = []
    monkeypatch.setattr(deps, "engine", fake_engine, raising=False)

    assert getattr(client, method)(path).status_code == 401

    alice_token = _token(client, "alice")
    authed = getattr(client, method)(
        path, headers={"Authorization": f"Bearer {alice_token}"}
    )
    assert authed.status_code == 200


def test_public_health_remains_open_in_remote_mode(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_status_and_legacy_routes_work_in_local_single_user_mode(
    client, monkeypatch
):
    import api.dependencies as deps

    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", False, raising=False)
    fake_engine = MagicMock()
    fake_engine.summary.return_value = {"agents": [], "count": 0}
    fake_engine.get_metrics.return_value = {}
    fake_engine.get_events.return_value = []
    monkeypatch.setattr(deps, "engine", fake_engine, raising=False)

    assert client.get("/api/status").status_code == 200
    assert client.get("/api/metrics").status_code == 200
    assert client.get("/api/events").status_code == 200
    assert client.post("/api/review").status_code == 200
    assert client.post("/api/fix").status_code == 200
    assert client.post("/api/run").status_code == 200
