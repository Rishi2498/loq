"""FastAPI route tests for /api/assistant/agent/* (Phase 5).

The LLM planner is mocked so these tests never require Ollama. Each test
uses a temporary assistant database and user-scoped headers.
"""

import os
import tempfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

import assistant.db as db_module
from assistant import security
from assistant.db import init_db
from assistant.planning import ToolPlan, ToolPlanStep
from assistant.tools import registry as tool_registry
from assistant.tools.registry import Tool


H = {"X-User-Id": "user1"}


@pytest.fixture
def fresh_db(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    monkeypatch.setattr(
        db_module.settings, "ASSISTANT_OWNER_IDS", "dev-user,user1,user2"
    )
    security._extra_grants.clear()
    init_db()
    yield path
    security._extra_grants.clear()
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
def client(fresh_db):
    from api.app import app

    return TestClient(app)


def _plan(tool, requires_approval=False, value="x"):
    return ToolPlan(
        intent="test",
        explanation="Test plan",
        steps=[
            ToolPlanStep(
                step=1,
                tool=tool,
                description="Do the thing",
                arguments={"value": value},
                requires_approval=requires_approval,
                depends_on=[],
            )
        ],
        clarification_needed=False,
        clarification_question=None,
    )


def _register(name, requires_approval=False, permission="assistant:tools:read"):
    class Input(BaseModel):
        value: str = "x"

    def run(*, user_id, **kwargs):
        return {"ok": True, "result": {"value": kwargs.get("value", "x")}}

    tool_registry.register(Tool(
        name=name,
        description=f"Route test tool {name}",
        input_schema=Input,
        func=run,
        requires_approval=requires_approval,
        permission=permission,
    ))
    security.grant("user1", permission)


def _create(client, tool, **plan_kwargs):
    with patch(
        "assistant.planning.ToolPlanningService.plan",
        lambda self, u, m, memories=None: _plan(tool, **plan_kwargs),
    ):
        return client.post(
            "/api/assistant/agent/plan",
            json={"goal": "Do the thing"},
            headers=H,
        )


def test_create_list_get_execute_and_cancel(client):
    _register("agent_route_read")
    created = _create(client, "agent_route_read")
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "ready"
    assert len(body["subtasks"]) == 1
    plan_id = body["id"]

    listed = client.get("/api/assistant/agent/plans", headers=H)
    assert listed.status_code == 200
    assert [p["id"] for p in listed.json()] == [plan_id]

    fetched = client.get(
        f"/api/assistant/agent/plans/{plan_id}", headers=H
    )
    assert fetched.status_code == 200
    assert fetched.json()["goal"] == "Do the thing"

    executed = client.post(
        f"/api/assistant/agent/plans/{plan_id}/execute",
        json={},
        headers=H,
    )
    assert executed.status_code == 200
    assert executed.json()["status"] == "completed"

    cancelled = client.post(
        f"/api/assistant/agent/plans/{plan_id}/cancel", json={}, headers=H
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_write_step_waits_for_approval_then_executes(client):
    _register(
        "agent_route_write",
        requires_approval=True,
        permission="assistant:tasks:write",
    )
    created = _create(
        client, "agent_route_write", requires_approval=True
    )
    assert created.status_code == 201
    body = created.json()
    plan_id = body["id"]
    subtask_id = body["subtasks"][0]["id"]

    waiting = client.post(
        f"/api/assistant/agent/plans/{plan_id}/execute",
        json={},
        headers=H,
    )
    assert waiting.status_code == 200
    assert waiting.json()["status"] == "waiting_for_approval"

    approved = client.post(
        f"/api/assistant/agent/plans/{plan_id}/approve",
        json={"subtask_id": subtask_id},
        headers=H,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"


def test_plans_are_owner_scoped(client):
    _register("agent_route_owned")
    plan_id = _create(client, "agent_route_owned").json()["id"]

    other = {"X-User-Id": "user2"}
    assert client.get(
        f"/api/assistant/agent/plans/{plan_id}", headers=other
    ).status_code == 404
    assert client.post(
        f"/api/assistant/agent/plans/{plan_id}/execute",
        json={},
        headers=other,
    ).status_code == 404
    assert client.get("/api/assistant/agent/plans", headers=other).json() == []
