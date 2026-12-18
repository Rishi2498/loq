"""Projects endpoints surface persisted workspaces without 404ing."""

import json
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import api.routes as routes_module
import assistant.db as db_module
from api.app import app
from assistant import auth as auth_module
from config.settings import settings
from services.project_registry import ProjectRegistry
from tests.test_stage1_auth import _token


JWT_SECRET = "stage4a-test-secret-at-least-16-chars"


def _write_project(root, pid, name="My Project"):
    ws = root / pid
    (ws / ".loq").mkdir(parents=True)
    (ws / ".loq" / "project_state.json").write_text(
        json.dumps(
            {
                "user_request": "Build a UI.",
                "project_name": name,
                "workspace": str(ws),
                "status": "workflow_completed",
                "execution_success": True,
                "generated_files": ["package.json", "src/App.jsx"],
                "project_info": {
                    "framework": "vite",
                    "language": "javascript",
                },
                "metadata": {
                    "workspace": str(ws),
                    "attempt_id": "Executor:1",
                    "framework": "vite",
                },
                "execution_report": {
                    "success": True,
                    "exit_code": 0,
                },
            }
        ),
        encoding="utf-8",
    )
    return ws


@pytest.fixture
def auth_client(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)

    monkeypatch.setattr(db_module, "_engine", None, raising=False)
    monkeypatch.setattr(db_module, "_SessionLocal", None, raising=False)
    monkeypatch.setattr(
        db_module.settings,
        "ASSISTANT_DB_PATH",
        path,
        raising=False,
    )
    monkeypatch.setattr(
        db_module.settings,
        "AUTH_REQUIRED",
        True,
        raising=False,
    )
    monkeypatch.setattr(
        settings,
        "AUTH_REQUIRED",
        True,
        raising=False,
    )
    monkeypatch.setenv("LOQAI_JWT_SECRET", JWT_SECRET)

    db_module.init_db()

    yield TestClient(app)

    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    try:
        os.unlink(path)
    except PermissionError:
        pass


class FakeOpener:
    def __init__(self):
        self.calls = []

    def open(self, project_id):
        self.calls.append(project_id)
        return {"project_id": project_id}

    def availability(self):
        return {"available": True}


def _identity(client, username):
    token = _token(client, username)
    payload = auth_module.decode_access_token(token)
    assert payload is not None
    return token, payload["sub"]


def _install_registry(monkeypatch, root, registry):
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", root, raising=False)
    monkeypatch.setattr(routes_module, "get_registry", lambda: registry)


def _registered_project(root, pid, owner_id=None, name="My Project"):
    workspace = _write_project(root, pid, name)
    registry = ProjectRegistry(root)
    registry.register(
        pid,
        workspace,
        owner_id=owner_id,
        name=name,
    )
    return registry, workspace


def _install_opener(monkeypatch, opener):
    monkeypatch.setattr(routes_module, "get_opener", lambda: opener)


def test_list_projects(monkeypatch, tmp_path):
    for pid in ("p1", "p2"):
        _write_project(tmp_path, pid)
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)
    from services.project_registry import ProjectRegistry
    monkeypatch.setattr(routes_module, "get_registry", lambda: ProjectRegistry(tmp_path))

    client = TestClient(app)
    res = client.get("/api/projects")

    assert res.status_code == 200
    data = res.json()
    assert {p["id"] for p in data["projects"]} == {"p1", "p2"}

    p = next(x for x in data["projects"] if x["id"] == "p1")
    assert p.get("project_name") == "My Project" or p.get("name") == "My Project"
    assert "vite" in [t.lower() for t in p.get("technologies", [])]
    # list returns summary; execution details live in detail/last_result when present
    assert p.get("status") == "workflow_completed" or p.get("last_result") is not None


def test_get_project_exists(monkeypatch, tmp_path):
    _write_project(tmp_path, "p1")
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)
    from services.project_registry import ProjectRegistry
    monkeypatch.setattr(routes_module, "get_registry", lambda: ProjectRegistry(tmp_path))

    client = TestClient(app)
    res = client.get("/api/projects/p1")

    assert res.status_code == 200
    assert res.json()["project"]["id"] == "p1"


def test_get_project_missing_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)
    from services.project_registry import ProjectRegistry
    monkeypatch.setattr(routes_module, "get_registry", lambda: ProjectRegistry(tmp_path))

    client = TestClient(app)

    assert client.get("/api/projects/nope").status_code == 404


def test_projects_skip_non_project_dirs(monkeypatch, tmp_path):
    (tmp_path / "plans").mkdir()
    _write_project(tmp_path, "p1")
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)
    from services.project_registry import ProjectRegistry
    monkeypatch.setattr(routes_module, "get_registry", lambda: ProjectRegistry(tmp_path))

    client = TestClient(app)
    ids = [p["id"] for p in client.get("/api/projects").json()["projects"]]

    assert ids == ["p1"]


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/projects"),
        ("get", "/api/projects/p1"),
        ("get", "/api/projects/p1/files"),
        ("post", "/api/projects/p1/open-vscode"),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer invalid.token.here"},
    ],
)
def test_project_endpoints_401_without_valid_jwt(auth_client, method, path, headers):
    response = getattr(auth_client, method)(path, headers=headers)
    assert response.status_code == 401


def test_jwt_owner_can_access_project_endpoints(auth_client, monkeypatch, tmp_path):
    token, user_id = _identity(auth_client, "alice")
    registry, workspace = _registered_project(tmp_path, "p1", user_id)
    (workspace / "main.py").write_text("print('ok')\n", encoding="utf-8")
    opener = FakeOpener()

    _install_registry(monkeypatch, tmp_path, registry)
    _install_opener(monkeypatch, opener)

    headers = {"Authorization": f"Bearer {token}"}

    listed = auth_client.get("/api/projects", headers=headers)
    assert listed.status_code == 200
    assert "p1" in [p["id"] for p in listed.json()["projects"]]

    detail = auth_client.get("/api/projects/p1", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["project"]["id"] == "p1"

    files = auth_client.get("/api/projects/p1/files", headers=headers)
    assert files.status_code == 200
    assert "main.py" in files.json()["files"]

    opened = auth_client.post("/api/projects/p1/open-vscode", headers=headers)
    assert opened.status_code == 200
    assert opener.calls == ["p1"]


def test_other_user_and_spoofed_header_cannot_access_project(
    auth_client,
    monkeypatch,
    tmp_path,
):
    alice_token, alice_user_id = _identity(auth_client, "alice")
    bob_token, _ = _identity(auth_client, "bob")
    registry, _ = _registered_project(tmp_path, "p1", alice_user_id)
    opener = FakeOpener()

    _install_registry(monkeypatch, tmp_path, registry)
    _install_opener(monkeypatch, opener)

    headers = {
        "Authorization": f"Bearer {bob_token}",
        "X-User-Id": "alice",
    }

    listed = auth_client.get("/api/projects", headers=headers)
    assert listed.status_code == 200
    assert "p1" not in [p["id"] for p in listed.json()["projects"]]

    assert auth_client.get("/api/projects/p1", headers=headers).status_code == 403
    assert auth_client.get("/api/projects/p1/files", headers=headers).status_code == 403
    assert auth_client.post(
        "/api/projects/p1/open-vscode",
        headers=headers,
    ).status_code == 403
    assert opener.calls == []

    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    assert auth_client.get("/api/projects/p1", headers=alice_headers).status_code == 200


def test_legacy_empty_owner_visible_to_dev_user(monkeypatch, tmp_path):
    workspace = _write_project(tmp_path, "legacy")
    (workspace / "main.py").write_text("print('ok')\n", encoding="utf-8")
    registry = ProjectRegistry(tmp_path)

    _install_registry(monkeypatch, tmp_path, registry)

    client = TestClient(app)

    listed = client.get("/api/projects")
    assert listed.status_code == 200
    assert "legacy" in [p["id"] for p in listed.json()["projects"]]

    assert client.get("/api/projects/legacy").status_code == 200
    assert "main.py" in client.get("/api/projects/legacy/files").json()["files"]


def test_legacy_empty_owner_denied_to_jwt_user(auth_client, monkeypatch, tmp_path):
    token, _ = _identity(auth_client, "bob")
    _write_project(tmp_path, "legacy")
    registry = ProjectRegistry(tmp_path)
    opener = FakeOpener()

    _install_registry(monkeypatch, tmp_path, registry)
    _install_opener(monkeypatch, opener)

    headers = {"Authorization": f"Bearer {token}"}

    listed = auth_client.get("/api/projects", headers=headers)
    assert listed.status_code == 200
    assert "legacy" not in [p["id"] for p in listed.json()["projects"]]

    assert auth_client.get("/api/projects/legacy", headers=headers).status_code == 403
    assert auth_client.get(
        "/api/projects/legacy/files",
        headers=headers,
    ).status_code == 403
    assert auth_client.post(
        "/api/projects/legacy/open-vscode",
        headers=headers,
    ).status_code == 403
    assert opener.calls == []
