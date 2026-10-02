"""Projects endpoints surface persisted workspaces without 404ing."""

import json

from fastapi.testclient import TestClient

import api.routes as routes_module
from api.app import app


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


def test_list_projects(monkeypatch, tmp_path):
    for pid in ("p1", "p2"):
        _write_project(tmp_path, pid)
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)

    client = TestClient(app)
    res = client.get("/api/projects")

    assert res.status_code == 200
    data = res.json()
    assert {p["id"] for p in data["projects"]} == {"p1", "p2"}

    p = next(x for x in data["projects"] if x["id"] == "p1")
    assert p["project_name"] == "My Project"
    assert p["execution_success"] is True
    assert "vite" in [t.lower() for t in p["technologies"]]
    assert p["execution_report"]["success"] is True


def test_get_project_exists(monkeypatch, tmp_path):
    _write_project(tmp_path, "p1")
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)

    client = TestClient(app)
    res = client.get("/api/projects/p1")

    assert res.status_code == 200
    assert res.json()["project"]["id"] == "p1"


def test_get_project_missing_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)

    client = TestClient(app)

    assert client.get("/api/projects/nope").status_code == 404


def test_projects_skip_non_project_dirs(monkeypatch, tmp_path):
    (tmp_path / "plans").mkdir()
    _write_project(tmp_path, "p1")
    monkeypatch.setattr(routes_module, "_WORKSPACE_ROOT", tmp_path)

    client = TestClient(app)
    ids = [p["id"] for p in client.get("/api/projects").json()["projects"]]

    assert ids == ["p1"]