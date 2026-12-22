"""Authorization and ownership tests for every endpoint in api.workspaces."""

from __future__ import annotations

import json
import os
import tempfile
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import api.workspaces as workspaces_module
import assistant.db as db_module
from api.server import app
from config.settings import settings
from services.active_project import ActiveProjectStore
from services.evaluation_engine import EvaluationEngine
from services.project_registry import ProjectRegistry
from services.workspace_service import WorkspaceService
from tests.test_stage1_auth import _token

JWT_SECRET = "workspaces-auth-test-secret-16chars"


def _seed_workspace(root, project_id: str, name: str = "Demo App") -> str:
    ws = root / project_id
    (ws / ".loq").mkdir(parents=True, exist_ok=True)
    (ws / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (ws / ".loq" / "project_state.json").write_text(
        json.dumps(
            {
                "user_request": "Build demo.",
                "project_name": name,
                "workspace": str(ws),
                "status": "workflow_completed",
                "execution_success": True,
                "generated_files": ["app.py"],
                "project_info": {"framework": "python", "language": "python"},
                "execution_report": {"success": True, "exit_code": 0},
            }
        ),
        encoding="utf-8",
    )
    return str(ws)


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

    import services.project_registry as registry_module

    registry = ProjectRegistry(root=tmp_path)
    active_store = ActiveProjectStore(root=tmp_path)
    ws_service = WorkspaceService(registry=registry)
    eval_engine = EvaluationEngine()

    fake_opener = MagicMock()
    fake_opener.inspect.return_value = {"installed": True, "project_id": "ok"}
    fake_opener.open.return_value = {"success": True, "opened": True}
    fake_opener.open_file.return_value = {"success": True, "opened": True}

    monkeypatch.setattr(registry_module, "get_registry", lambda: registry)
    monkeypatch.setattr(workspaces_module, "get_registry", lambda: registry)
    monkeypatch.setattr(workspaces_module, "get_active_store", lambda: active_store)
    monkeypatch.setattr(workspaces_module, "workspace_service", ws_service)
    monkeypatch.setattr(workspaces_module, "evaluation_engine", eval_engine)
    monkeypatch.setattr(workspaces_module, "get_opener", lambda: fake_opener)

    client = TestClient(app)
    from assistant import auth as auth_module

    alice_token = _token(client, "alice")
    bob_token = _token(client, "bob")
    alice_id = auth_module.decode_access_token(alice_token)["sub"]
    bob_id = auth_module.decode_access_token(bob_token)["sub"]

    # Create three projects: alice, bob, legacy (empty owner_id)
    alice_ws = _seed_workspace(tmp_path, "alice-proj", name="Alice App")
    bob_ws = _seed_workspace(tmp_path, "bob-proj", name="Bob App")
    legacy_ws = _seed_workspace(tmp_path, "legacy-proj", name="Legacy App")

    registry.register("alice-proj", alice_ws, owner_id=alice_id, name="Alice App")
    registry.register("bob-proj", bob_ws, owner_id=bob_id, name="Bob App")
    registry.register("legacy-proj", legacy_ws, owner_id="", name="Legacy App")

    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    yield {
        "client": client,
        "registry": registry,
        "active": active_store,
        "alice": alice_headers,
        "bob": bob_headers,
        "opener": fake_opener,
    }

    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    try:
        os.unlink(db_path)
    except OSError:
        pass


def test_public_health_and_vscode_status_remain_accessible(env):
    client = env["client"]
    assert client.get("/health").status_code == 200
    assert client.get("/health/ready").status_code == 200
    assert client.get("/api/vscode/status").status_code == 200


@pytest.mark.parametrize(
    "method,path,json_body",
    [
        ("GET", "/api/workspaces", None),
        ("POST", "/api/workspaces", {"project_name": "New"}),
        ("GET", "/api/workspaces/active/current", None),
        ("POST", "/api/workspaces/active/select", {"project_id": "alice-proj"}),
        ("DELETE", "/api/workspaces/active/current", None),
        ("POST", "/api/workspaces/resolve", {"project_id": "alice-proj"}),
        ("GET", "/api/workspaces/alice-proj", None),
        ("GET", "/api/workspaces/alice-proj/files", None),
        ("GET", "/api/workspaces/alice-proj/inspect", None),
        ("GET", "/api/workspaces/alice-proj/files/app.py", None),
        ("POST", "/api/workspaces/alice-proj/files", {"path": "x.py", "content": "1"}),
        ("PUT", "/api/workspaces/alice-proj/files/app.py", {"content": "1"}),
        ("PATCH", "/api/workspaces/alice-proj/files/app.py", {"old": "hello", "new": "hi"}),
        ("DELETE", "/api/workspaces/alice-proj/files/app.py", None),
        ("POST", "/api/workspaces/alice-proj/files-move", {"source": "a", "destination": "b"}),
        ("GET", "/api/workspaces/alice-proj/evaluation", None),
        ("POST", "/api/workspaces/alice-proj/evaluate", None),
        ("POST", "/api/workspaces/alice-proj/repair", {}),
        ("GET", "/api/workspaces/alice-proj/vscode", None),
        ("POST", "/api/workspaces/alice-proj/vscode/open", None),
        ("POST", "/api/workspaces/alice-proj/vscode/open-file", {"path": "app.py"}),
    ],
)
def test_unauthenticated_requests_rejected_401(env, method, path, json_body):
    resp = env["client"].request(method, path, json=json_body)
    assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


def test_list_workspaces_filters_other_and_legacy_owners(env):
    env["active"].set("bob-proj", reason="test")
    resp = env["client"].get("/api/workspaces", headers=env["alice"])
    assert resp.status_code == 200
    body = resp.json()
    ids = [p["project_id"] for p in body["projects"]]
    assert ids == ["alice-proj"]
    assert body["count"] == 1
    assert body["active"] is None


def test_active_project_endpoints_enforce_ownership(env):
    client = env["client"]
    env["active"].set("bob-proj", reason="test")

    # GET hides bob's active project from alice
    r_get = client.get("/api/workspaces/active/current", headers=env["alice"])
    assert r_get.status_code == 200
    assert r_get.json() == {"active": None, "project": None}

    # DELETE refuses to clear bob's active project as alice
    r_del = client.delete("/api/workspaces/active/current", headers=env["alice"])
    assert r_del.status_code == 403
    assert env["active"].get()["project_id"] == "bob-proj"

    # Legacy empty-owner active project is also hidden & protected
    env["active"].set("legacy-proj", reason="test")
    assert client.get("/api/workspaces/active/current", headers=env["alice"]).json() == {
        "active": None,
        "project": None,
    }
    assert client.delete("/api/workspaces/active/current", headers=env["alice"]).status_code == 403

    # Bob can see and clear his own active project
    env["active"].set("bob-proj", reason="test")
    r_bob_get = client.get("/api/workspaces/active/current", headers=env["bob"])
    assert r_bob_get.status_code == 200
    assert r_bob_get.json()["project"]["project_id"] == "bob-proj"
    assert client.delete("/api/workspaces/active/current", headers=env["bob"]).status_code == 200
    assert env["active"].get() is None

    # POST /active/select enforces 403 for other/legacy, 404 for unknown
    assert (
        client.post(
            "/api/workspaces/active/select",
            json={"project_id": "bob-proj"},
            headers=env["alice"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/workspaces/active/select",
            json={"project_id": "legacy-proj"},
            headers=env["alice"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/workspaces/active/select",
            json={"project_id": "does-not-exist"},
            headers=env["alice"],
        ).status_code
        == 404
    )


def test_resolve_endpoint_enforces_ownership_and_hides_legacy(env):
    client = env["client"]
    env["active"].set("bob-proj", reason="test")

    # Explicit cross-user and legacy ids -> 403; unknown -> 404
    assert (
        client.post(
            "/api/workspaces/resolve",
            json={"project_id": "bob-proj"},
            headers=env["alice"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/workspaces/resolve",
            json={"project_id": "legacy-proj"},
            headers=env["alice"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/workspaces/resolve",
            json={"project_id": "missing-proj"},
            headers=env["alice"],
        ).status_code
        == 404
    )

    # Reference lookup must not resolve another user's or legacy project
    assert (
        client.post(
            "/api/workspaces/resolve",
            json={"reference": "Bob App"},
            headers=env["alice"],
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/workspaces/resolve",
            json={"reference": "Legacy App"},
            headers=env["alice"],
        ).status_code
        == 404
    )

    # Fallback skips bob's active project and selects alice's single owned project
    r = client.post("/api/workspaces/resolve", json={}, headers=env["alice"])
    assert r.status_code == 200
    assert r.json() == {"project_id": "alice-proj", "mode": "single"}


@pytest.mark.parametrize(
    "method,path_template,json_body",
    [
        ("GET", "/api/workspaces/{pid}", None),
        ("GET", "/api/workspaces/{pid}/files", None),
        ("GET", "/api/workspaces/{pid}/inspect", None),
        ("GET", "/api/workspaces/{pid}/files/app.py", None),
        ("POST", "/api/workspaces/{pid}/files", {"path": "new.py", "content": "x = 1\n"}),
        ("PUT", "/api/workspaces/{pid}/files/app.py", {"content": "print('updated')\n"}),
        ("PATCH", "/api/workspaces/{pid}/files/app.py", {"old": "hello", "new": "hi"}),
        ("POST", "/api/workspaces/{pid}/files-move", {"source": "app.py", "destination": "app2.py"}),
        ("DELETE", "/api/workspaces/{pid}/files/app2.py", None),
        ("GET", "/api/workspaces/{pid}/evaluation", None),
        ("POST", "/api/workspaces/{pid}/evaluate", None),
        ("POST", "/api/workspaces/{pid}/repair", {}),
        ("GET", "/api/workspaces/{pid}/vscode", None),
        ("POST", "/api/workspaces/{pid}/vscode/open", None),
        ("POST", "/api/workspaces/{pid}/vscode/open-file", {"path": "app.py"}),
    ],
)
def test_project_endpoints_enforce_owner_cross_user_legacy_and_not_found(
    env, method, path_template, json_body
):
    client = env["client"]

    # Cross-user -> 403
    r_other = client.request(
        method, path_template.format(pid="bob-proj"), json=json_body, headers=env["alice"]
    )
    assert r_other.status_code == 403, f"cross-user {method} {path_template}: {r_other.status_code}"

    # Legacy empty-owner -> 403 for JWT user
    r_legacy = client.request(
        method, path_template.format(pid="legacy-proj"), json=json_body, headers=env["alice"]
    )
    assert r_legacy.status_code == 403, f"legacy {method} {path_template}: {r_legacy.status_code}"

    # Unknown project -> 404
    r_missing = client.request(
        method, path_template.format(pid="does-not-exist"), json=json_body, headers=env["alice"]
    )
    assert r_missing.status_code == 404, f"missing {method} {path_template}: {r_missing.status_code}"

    # Owner -> 200 (for delete test, ensure target exists first)
    if method == "DELETE":
        client.post(
            "/api/workspaces/alice-proj/files",
            json={"path": "app2.py", "content": "tmp\n"},
            headers=env["alice"],
        )
    r_owner = client.request(
        method, path_template.format(pid="alice-proj"), json=json_body, headers=env["alice"]
    )
    assert r_owner.status_code == 200, f"owner {method} {path_template}: {r_owner.status_code} {r_owner.text}"


@pytest.mark.parametrize(
    "method,path,json_body",
    [
        ("POST", "/api/workspaces/alice-proj/files", {"path": "x.py", "content": "1"}),
        ("PUT", "/api/workspaces/alice-proj/files/app.py", {"content": "1"}),
        ("PATCH", "/api/workspaces/alice-proj/files/app.py", {"old": "hello", "new": "hi"}),
        ("DELETE", "/api/workspaces/alice-proj/files/app.py", None),
        ("POST", "/api/workspaces/alice-proj/files-move", {"source": "a", "destination": "b"}),
        ("POST", "/api/workspaces/alice-proj/repair", {}),
    ],
)
def test_confirmation_required_returns_428(env, monkeypatch, method, path, json_body):
    monkeypatch.setattr(settings, "REQUIRE_CONFIRMATION", True, raising=False)
    r = env["client"].request(method, path, json=json_body, headers=env["alice"])
    assert r.status_code == 428, f"{method} {path} returned {r.status_code}"
