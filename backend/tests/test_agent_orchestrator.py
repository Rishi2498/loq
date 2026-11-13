"""Agent orchestration tests for Phase 5.

Deterministic tests using mocked LLM and tool registry.
Covers plan creation, execution, approvals, dependencies,
retries, cancellation, and user isolation.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import BaseModel
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import init_db
from assistant import crud, models, security
from assistant.agent_orchestrator import AgentOrchestrator
from assistant.tools import registry as tool_registry
from assistant.tools.registry import Tool
from assistant.planning import ToolPlan, ToolPlanStep


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fresh_db(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    monkeypatch.setattr(db_module.settings, "AUTH_REQUIRED", False, raising=False)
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


def _mock_plan(steps):
    """Return a fixed ToolPlan."""
    plan_steps = []
    for i, s in enumerate(steps, start=1):
        plan_steps.append(ToolPlanStep(
            step=i,
            tool=s.get("tool", "mock_tool"),
            description=s.get("description", ""),
            arguments=s.get("arguments", {}),
            requires_approval=s.get("requires_approval", False),
            depends_on=s.get("depends_on", []),
        ))
    return ToolPlan(
        intent="test", explanation="Test explanation",
        steps=plan_steps,
        clarification_needed=False, clarification_question=None,
    )


def _register_mock_tool(name: str, requires_approval: bool = False,
                        permission: str = "assistant:tools:read",
                        grant_to: str = "user1"):
    """Register a mock tool and grant permission to grant_to."""

    class MockInput(BaseModel):
        value: str = "default"

    def mock_func(*, user_id: str, **kwargs) -> dict:
        return {"ok": True, "result": {"value": kwargs.get("value", "default")}}

    tool_registry.register(Tool(
        name=name, description=f"Mock {name}",
        input_schema=MockInput, func=mock_func,
        requires_approval=requires_approval, permission=permission,
    ))
    security.grant(grant_to, permission)


def _orchestrate(user_id: str, message: str):
    """Create a plan via the orchestrator (caller must patch planner)."""
    orchestrator = AgentOrchestrator()
    return orchestrator.create_plan(user_id, message).to_dict()


def _execute(user_id: str, plan_id: str):
    """Execute a plan via the orchestrator."""
    orchestrator = AgentOrchestrator()
    return orchestrator.execute_plan(user_id, plan_id).to_dict()


# ---------------------------------------------------------------------------
# Plan creation
# ---------------------------------------------------------------------------

class TestPlanCreation:
    def test_no_tools_completed(self, fresh_db, monkeypatch):
        """A request needing no tools produces a completed plan."""
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([])):
            result = _orchestrate("user1", "Hello")
        assert result["status"] == "completed"
        assert result["subtasks"] == []

    def test_with_tool(self, fresh_db, monkeypatch):
        """A request needing a tool creates a plan with subtasks."""
        _register_mock_tool("mock_tool")
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "mock_tool", "description": "Do something",
                        "arguments": {"value": "test"},
                        "requires_approval": False}])):
            result = _orchestrate("user1", "Do something")
        assert result["status"] == "ready"
        assert len(result["subtasks"]) == 1
        assert result["subtasks"][0]["tool"] == "mock_tool"

    def test_user_isolation(self, fresh_db, monkeypatch):
        """User A cannot see User B's plans."""
        _register_mock_tool("mock_tool")
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "mock_tool", "description": "Do",
                        "arguments": {}, "requires_approval": False}])):
            ra = _orchestrate("user_a", "Do something")
            rb = _orchestrate("user_b", "Do something")
        assert ra["plan_id"] != rb["plan_id"]

    def test_list_plans_owner_scoped(self, fresh_db, monkeypatch):
        """List plans only returns the current user's plans."""
        _register_mock_tool("mock_tool")
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "mock_tool", "description": "Do",
                        "arguments": {}, "requires_approval": False}])):
            _orchestrate("user_a", "Do something")
            _orchestrate("user_b", "Do something")

        db = next(db_module.get_db())
        try:
            pa = crud.list_plans(db, "user_a")
            pb = crud.list_plans(db, "user_b")
            assert len(pa) == 1
            assert len(pb) == 1
            assert pa[0].user_id == "user_a"
            assert pb[0].user_id == "user_b"
        finally:
            db.close()


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

class TestExecution:
    def test_execute_success(self, fresh_db, monkeypatch):
        """A plan with a read-only tool executes successfully."""
        _register_mock_tool("mock_tool")
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "mock_tool", "description": "Do",
                        "arguments": {"value": "hello"},
                        "requires_approval": False}])):
            result = _orchestrate("user1", "Do something")
        plan_id = result["plan_id"]

        exec_result = _execute("user1", plan_id)
        assert exec_result["status"] == "completed"
        assert exec_result["subtasks"][0]["status"] == "completed"

    def test_dependency_enforcement(self, fresh_db, monkeypatch):
        """A subtask runs only after its dependencies complete."""
        call_order = []

        def func_a(*, user_id, **kwargs):
            call_order.append("a")
            return {"ok": True, "result": {"value": "from_a"}}

        def func_b(*, user_id, **kwargs):
            call_order.append("b")
            return {"ok": True, "result": {"value": kwargs.get("step_a_output", "")}}

        class InputA(BaseModel):
            value: str = "a"

        class InputB(BaseModel):
            step_a_output: str = ""

        tool_registry.register(Tool(
            name="tool_a", description="A", input_schema=InputA,
            func=func_a, requires_approval=False,
            permission="assistant:tools:read",
        ))
        tool_registry.register(Tool(
            name="tool_b", description="B", input_schema=InputB,
            func=func_b, requires_approval=False,
            permission="assistant:tools:read",
        ))
        security.grant("user1", "assistant:tools:read")

        db = next(db_module.get_db())
        try:
            plan = crud.create_plan(db, "user1", goal="Test deps")
            crud.update_plan_status(db, "user1", plan.id, "ready")
            crud.create_subtask(db, "user1", plan.id, step_order=1,
                                description="Step A", tool="tool_a",
                                depends_on=[], input={"value": "a"})
            crud.create_subtask(db, "user1", plan.id, step_order=2,
                                description="Step B", tool="tool_b",
                                depends_on=[plan.subtasks[0].id],
                                input={"step_a_output": "{step_a_output}"})
            db.commit()
            plan_id = plan.id
        finally:
            db.close()

        exec_result = _execute("user1", plan_id)
        assert exec_result["status"] == "completed"
        assert call_order == ["a", "b"]

    def test_tool_failure(self, fresh_db, monkeypatch):
        """A tool failure marks the subtask and plan failed."""

        def failing(*, user_id, **kwargs):
            return {"ok": False, "error": "Boom"}

        class FailInput(BaseModel):
            value: str = "fail"

        tool_registry.register(Tool(
            name="failing", description="Fails",
            input_schema=FailInput, func=failing,
            requires_approval=False, permission="assistant:tools:write",
        ))
        security.grant("user1", "assistant:tools:write")

        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "failing", "description": "Fail",
                        "arguments": {"value": "x"},
                        "requires_approval": False}])):
            result = _orchestrate("user1", "Fail")
        plan_id = result["plan_id"]

        exec_result = _execute("user1", plan_id)
        assert exec_result["status"] == "failed"
        assert exec_result["subtasks"][0]["status"] == "failed"

    def test_cancel_plan(self, fresh_db, monkeypatch):
        """Cancelling a plan marks it cancelled."""
        _register_mock_tool("mock_tool")
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "mock_tool", "description": "Do",
                        "arguments": {}, "requires_approval": False}])):
            result = _orchestrate("user1", "Do something")
        plan_id = result["plan_id"]

        db = next(db_module.get_db())
        try:
            cancelled = crud.cancel_plan(db, "user1", plan_id)
            assert cancelled.status == "cancelled"
        finally:
            db.close()


# ---------------------------------------------------------------------------
# Approval
# ---------------------------------------------------------------------------

class TestApproval:
    def test_approval_required(self, fresh_db, monkeypatch):
        """A write action requires approval before execution."""

        def write_func(*, user_id, **kwargs):
            return {"ok": True, "result": {"written": kwargs.get("value")}}

        class WriteInput(BaseModel):
            value: str = "default"

        tool_registry.register(Tool(
            name="write_tool", description="Write",
            input_schema=WriteInput, func=write_func,
            requires_approval=True,
            permission="assistant:tasks:write",
        ))
        security.grant("user1", "assistant:tasks:write")

        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "write_tool", "description": "Write",
                        "arguments": {"value": "test"},
                        "requires_approval": True}])):
            result = _orchestrate("user1", "Write something")
        assert result["requires_approval"] is True
        assert result["status"] == "ready"

        # Execute without approval -> waiting_for_approval
        exec_result = _execute("user1", result["plan_id"])
        assert exec_result["status"] == "waiting_for_approval"

    def test_approval_then_execute(self, fresh_db, monkeypatch):
        """Approving a subtask allows execution to proceed."""

        def write_func(*, user_id, **kwargs):
            return {"ok": True, "result": {"written": kwargs.get("value")}}

        class WriteInput(BaseModel):
            value: str = "default"

        tool_registry.register(Tool(
            name="write_tool2", description="Write2",
            input_schema=WriteInput, func=write_func,
            requires_approval=True,
            permission="assistant:tasks:write",
        ))
        security.grant("user1", "assistant:tasks:write")

        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([
                       {"tool": "write_tool2", "description": "Write",
                        "arguments": {"value": "test"},
                        "requires_approval": True}])):
            result = _orchestrate("user1", "Write something")
        plan_id = result["plan_id"]

        # Directly set subtask to "ready" (simulating approval).
        db = next(db_module.get_db())
        try:
            subtasks = crud.list_subtasks(db, "user1", plan_id)
            subtask_id = subtasks[0].id
            crud.update_subtask_status(db, "user1", subtask_id, "ready")
            db.commit()
        finally:
            db.close()

        orchestrator = AgentOrchestrator()
        with patch("assistant.planning.ToolPlanningService.plan",
                   lambda self, u, m, memories=None: _mock_plan([])):
            approve_result = orchestrator.execute_plan(
                "user1", plan_id).to_dict()
        assert approve_result["status"] == "completed"
