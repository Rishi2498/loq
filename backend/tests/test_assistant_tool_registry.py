"""Typed tool registry tests: schema validation, approval gating,
execution records, and no shell/unrestricted filesystem tools."""

import os
import tempfile

import pytest

import assistant.db as db_module
from assistant.db import get_db, init_db
from assistant import models
from assistant.tools import registry
from assistant.tools.registry import Tool, ToolResult


@pytest.fixture
def clean_registry():
    """Each test that wants a clean slate starts with an empty registry."""
    registry._tools.clear()
    yield
    registry._tools.clear()


@pytest.fixture
def fresh_db(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    init_db()
    yield path
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    os.unlink(path)

def _register_sample_tool(fresh_db, requires_approval=True):
    def echo_tool(*, user_id, message):
        return {"echo": message, "user": user_id}

    tool = Tool(
        name="echo",
        description="Echo a message back.",
        input_schema=None,
        func=echo_tool,
        requires_approval=requires_approval,
        permission="assistant:tools:read",
    )
    registry.register(tool)
    return tool


def test_register_and_list(fresh_db):
    _register_sample_tool(fresh_db)
    tools = registry.list_tools()
    assert any(t["name"] == "echo" for t in tools)
    assert all("input_schema" in t for t in tools)


def test_execute_read_tool_no_approval(fresh_db):
    def uppercase(*, user_id, text):
        return {"result": text.upper()}

    tool = Tool(
        name="uppercase",
        description="Uppercase text.",
        input_schema=None,
        func=uppercase,
        requires_approval=False,
        permission="assistant:tools:read",
    )
    registry.register(tool)

    result = registry.execute(user_id="user1", name="uppercase", arguments={"text": "hi"})
    assert result.ok is True
    assert result.result == {"result": "HI"}
    assert result.approval_required is False


def test_execute_write_tool_requires_approval(fresh_db):
    _register_sample_tool(fresh_db, requires_approval=True)

    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"}
    )
    assert result.ok is False
    assert result.approval_required is True
    assert result.approval_id is not None
    assert result.approval_status == "pending"
    assert "requires explicit approval" in result.error


def test_execute_after_approval(fresh_db):
    _register_sample_tool(fresh_db, requires_approval=True)

    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"}
    )
    approval_id = result.approval_id

    # Approve.
    assert registry.approve(approval_id, "user1") is True

    # Now execute with approved=True.
    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"},
        approved=True,
    )
    assert result.ok is True
    assert result.result == {"echo": "hello", "user": "user1"}


def test_execute_invalid_inputs(fresh_db):
    from pydantic import BaseModel

    class AddInput(BaseModel):
        a: int
        b: int

    def add_tool(*, user_id, a, b):
        return {"sum": a + b}

    tool = Tool(
        name="add",
        description="Add two numbers.",
        input_schema=AddInput,
        func=add_tool,
        requires_approval=False,
        permission="assistant:tools:read",
    )
    registry.register(tool)

    result = registry.execute(
        user_id="user1", name="add", arguments={"a": "not a number", "b": 2}
    )
    assert result.ok is False
    assert result.approval_status == "not_required"
    assert "Invalid inputs" in result.error


def test_execute_unknown_tool(fresh_db):
    result = registry.execute(user_id="user1", name="does_not_exist", arguments={})
    assert result.ok is False
    assert "Unknown tool" in result.error


def test_execution_record_audited(fresh_db):
    def tracker(*, user_id, value):
        return {"value": value}

    tool = Tool(
        name="tracker",
        description="Track a value.",
        input_schema=None,
        func=tracker,
        requires_approval=False,
        permission="assistant:tools:read",
    )
    registry.register(tool)

    result = registry.execute(user_id="user1", name="tracker", arguments={"value": 42})
    assert result is not None

    db = next(get_db())
    try:
        records = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user1", tool_name="tracker")
            .all()
        )
        assert len(records) == 1
        assert records[0].approval_status == "approved"
        assert records[0].error == ""
    finally:
        db.close()


def test_execute_returns_callable_actual_result(fresh_db):
    """Regression: the callable's return value must flow back out of
    ``execute`` — it must never be dropped (previously ``execute``
    returned ``None`` for tools that do not require approval)."""
    registry.register(
        Tool(
            name="tracker",
            description="Track a value.",
            input_schema=None,
            func=lambda *, user_id, value: {"value": value},
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    result = registry.execute(
        user_id="user1", name="tracker", arguments={"value": 42}
    )
    assert result is not None
    assert result.ok is True
    assert result.result == {"value": 42}


def test_callable_is_actually_invoked(fresh_db):
    """Regression: the registered callable must really run."""
    calls: list[dict] = []

    def spy(*, user_id, value):
        calls.append({"user_id": user_id, "value": value})
        return {"value": value}

    registry.register(
        Tool(
            name="spy",
            description="Record that it was called.",
            input_schema=None,
            func=spy,
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    registry.execute(user_id="user1", name="spy", arguments={"value": 7})
    assert calls == [{"user_id": "user1", "value": 7}]


def test_callable_exception_recorded_and_returned(fresh_db):
    """A raising callable must never produce a silent ``None``: the
    exception is recorded in the audit trail and returned as an error
    result per the established API contract."""

    def boom(*, user_id, value):
        raise RuntimeError("kaboom")

    registry.register(
        Tool(
            name="boom",
            description="Always raises.",
            input_schema=None,
            func=boom,
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    result = registry.execute(
        user_id="user1", name="boom", arguments={"value": 1}
    )
    assert result is not None
    assert result.ok is False
    assert "kaboom" in result.error

    db = next(get_db())
    try:
        records = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user1", tool_name="boom")
            .all()
        )
        assert len(records) == 1
        assert records[0].approval_status == "denied"
        assert "kaboom" in records[0].error
    finally:
        db.close()


def test_permission_does_not_bypass_approval(fresh_db):
    """A declared permission must not allow an approval-required tool to
    execute without explicit approval."""

    def destructive(*, user_id, value):
        return {"value": value}

    registry.register(
        Tool(
            name="destructive",
            description="Needs approval.",
            input_schema=None,
            func=destructive,
            requires_approval=True,
            permission="assistant:tasks:write",
        )
    )

    result = registry.execute(
        user_id="user1", name="destructive", arguments={"value": 1}
    )
    assert result.ok is False
    assert result.approval_required is True
    assert result.approval_status == "pending"
    assert result.approval_id is not None


def test_approved_true_without_approval_record_is_rejected(fresh_db):
    """``approved=True`` alone must not bypass approval: without a valid
    pending/approved record the execution is rejected."""
    _register_sample_tool(fresh_db, requires_approval=True)

    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hi"},
        approved=True,
    )
    assert result.ok is False
    assert "No valid pending approval" in result.error


def test_approval_is_single_use(fresh_db):
    """Each approval may be consumed exactly once."""
    _register_sample_tool(fresh_db, requires_approval=True)

    pending = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"}
    )
    registry.approve(pending.approval_id, "user1")

    first = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"},
        approved=True,
    )
    assert first.ok is True

    second = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hello"},
        approved=True,
    )
    assert second.ok is False
    assert "already been consumed" in second.error


def test_no_shell_tool_registered(fresh_db):
    """Shell execution and unrestricted filesystem tools must never be
    registered in the assistant tool registry."""
    names = [t["name"] for t in registry.list_tools()]
    forbidden = {"shell", "exec", "run_command", "execute_command", "rm", "rmdir"}
    assert not (set(names) & forbidden), names

