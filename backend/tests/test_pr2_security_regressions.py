"""Regression tests for PR #2 Alembic and ownership security fixes."""

from __future__ import annotations

import os
import queue
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import api.routes as routes_module
import assistant.db as db_module
from api.server import app
from assistant import auth as auth_module
from config.settings import settings
from models.agent_state import AgentState
from services.project_registry import ProjectRegistry
from tests.test_stage1_auth import _token

BACKEND_DIR = Path(__file__).resolve().parent.parent
JWT_SECRET = "pr2-security-regression-secret-16"


def test_alembic_creates_missing_sqlite_parent_dir_on_upgrade(tmp_path):
    missing_parent = tmp_path / "nested" / "missing_dir"
    db_file = missing_parent / "assistant.sqlite"
    assert not missing_parent.exists()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(cfg, "head")
    assert missing_parent.is_dir()
    assert db_file.is_file()

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert db_file.is_file()


@pytest.fixture
def env(tmp_path, monkeypatch):
    fd, db_path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)

    monkeypatch.setattr(db_module, "_engine", None, raising=False)
    monkeypatch.setattr(db_module, "_SessionLocal", None, raising=False)
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", db_path, raising=False)
    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", True, raising=False)
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True, raising=False)
    monkeypatch.setattr(settings, "API_KEY", "", raising=False)
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False, raising=False)
    monkeypatch.setattr(settings, "REQUIRE_CONFIRMATION", False, raising=False)
    monkeypatch.setattr(settings, "WORKSPACE", str(tmp_path), raising=False)
    monkeypatch.setenv("LOQAI_JWT_SECRET", JWT_SECRET)

    db_module.init_db()

    registry = ProjectRegistry(root=tmp_path)
    monkeypatch.setattr(routes_module, "get_registry", lambda: registry)

    # Create a legacy empty-owner project, a dev-user project, and an unregistered dir.
    legacy_ws = tmp_path / "legacy-proj"
    legacy_ws.mkdir(parents=True)
    registry.register("legacy-proj", legacy_ws, owner_id="", name="Legacy App")

    dev_ws = tmp_path / "dev-proj"
    dev_ws.mkdir(parents=True)
    registry.register("dev-proj", dev_ws, owner_id="dev-user", name="Dev App")

    unreg_ws = tmp_path / "unregistered-proj"
    unreg_ws.mkdir(parents=True)
    (unreg_ws / "secret.txt").write_text("private", encoding="utf-8")

    fake_opener = MagicMock()
    fake_opener.open.return_value = {"success": True, "opened": True}
    monkeypatch.setattr(routes_module, "get_opener", lambda: fake_opener)

    fake_controller = MagicMock()
    app.dependency_overrides[routes_module.get_controller] = lambda: fake_controller

    client = TestClient(app, raise_server_exceptions=False)
    alice_token = _token(client, "alice")
    alice_id = auth_module.decode_access_token(alice_token)["sub"]
    alice_headers = {"Authorization": f"Bearer {alice_token}"}

    alice_ws = tmp_path / "alice-proj"
    alice_ws.mkdir(parents=True)
    registry.register("alice-proj", alice_ws, owner_id=alice_id, name="Alice App")

    yield {
        "client": client,
        "registry": registry,
        "alice_id": alice_id,
        "alice": alice_headers,
        "opener": fake_opener,
        "controller": fake_controller,
    }

    app.dependency_overrides.pop(routes_module.get_controller, None)
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    try:
        os.unlink(db_path)
    except OSError:
        pass


def test_registry_resolve_denies_legacy_empty_owner_to_jwt_user(env):
    registry = env["registry"]
    record, candidates = registry.resolve("Legacy App", owner_id=env["alice_id"])
    assert record is None
    assert candidates == []

    dev_record, _ = registry.resolve("Legacy App", owner_id="dev-user")
    assert dev_record is not None
    assert dev_record.id == "legacy-proj"


def test_generate_rejects_legacy_project_takeover(env):
    client = env["client"]

    resp = client.post(
        "/api/generate",
        json={"project_id": "legacy-proj", "prompt": "Add a README"},
        headers=env["alice"],
    )
    assert resp.status_code == 403
    assert env["registry"].get("legacy-proj").owner_id == ""
    env["controller"].execute.assert_not_called()

    # Unknown explicit project must not leak legacy projects in candidates.
    resp_unknown = client.post(
        "/api/generate",
        json={"project_id": "no-such-project", "prompt": "Add a README"},
        headers=env["alice"],
    )
    assert resp_unknown.status_code == 200
    candidate_ids = [c["id"] for c in resp_unknown.json().get("candidates", [])]
    assert "legacy-proj" not in candidate_ids
    assert "dev-proj" not in candidate_ids


def test_generate_stream_enforces_owner_and_blocks_legacy_takeover(env):
    client = env["client"]

    # Explicit legacy project_id -> 403
    resp_legacy = client.post(
        "/api/generate-stream",
        json={"project_id": "legacy-proj", "prompt": "Modify legacy app"},
        headers=env["alice"],
    )
    assert resp_legacy.status_code == 403
    assert env["registry"].get("legacy-proj").owner_id == ""

    # Explicit dev-user project_id -> 403 (regression for missing current_user arg)
    resp_dev = client.post(
        "/api/generate-stream",
        json={"project_id": "dev-proj", "prompt": "Modify dev app"},
        headers=env["alice"],
    )
    assert resp_dev.status_code == 403
    env["controller"].execute.assert_not_called()


def test_unregistered_workspace_denied_on_files_and_vscode(env):
    client = env["client"]

    resp_files = client.get(
        "/api/projects/unregistered-proj/files",
        headers=env["alice"],
    )
    assert resp_files.status_code == 404

    resp_vscode = client.post(
        "/api/projects/unregistered-proj/open-vscode",
        headers=env["alice"],
    )
    assert resp_vscode.status_code == 404
    env["opener"].open.assert_not_called()


def test_open_vscode_does_not_fail_open_on_registry_error(env, monkeypatch):
    def _boom(_project_id):
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(env["registry"], "get", _boom)

    resp = env["client"].post(
        "/api/projects/dev-proj/open-vscode",
        headers=env["alice"],
    )
    assert resp.status_code == 500
    env["opener"].open.assert_not_called()


def _complete_state(state: AgentState) -> AgentState:
    return AgentState(
        user_request=state.user_request,
        workspace=state.workspace,
        status="workflow_completed",
        execution_success=True,
        generated_files=["README.md"],
        fixed_files=[],
        metadata=dict(state.metadata or {}),
    )


def test_owner_can_generate_on_own_project(env):
    env["controller"].execute.side_effect = _complete_state

    resp = env["client"].post(
        "/api/generate",
        json={"project_id": "alice-proj", "prompt": "Add a README"},
        headers=env["alice"],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["project_id"] == "alice-proj"
    assert body["mode"] == "modify"
    env["controller"].execute.assert_called_once()
    passed_state = env["controller"].execute.call_args.args[0]
    assert passed_state.metadata["owner_id"] == env["alice_id"]
    assert env["registry"].get("alice-proj").owner_id == env["alice_id"]


def test_owner_can_generate_stream_on_own_project(env):
    env["controller"].execute.side_effect = _complete_state
    env["controller"].events.subscribe.return_value = ("sub-1", queue.Queue())

    resp = env["client"].post(
        "/api/generate-stream",
        json={"project_id": "alice-proj", "prompt": "Add a README"},
        headers=env["alice"],
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")
    assert '"event": "accepted"' in resp.text
    assert '"project_id": "alice-proj"' in resp.text
    assert '"success": true' in resp.text
    env["controller"].execute.assert_called_once()
    passed_state = env["controller"].execute.call_args.args[0]
    assert passed_state.metadata["owner_id"] == env["alice_id"]
    assert env["registry"].get("alice-proj").owner_id == env["alice_id"]
