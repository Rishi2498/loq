"""Typed tool registry tests: schema validation, approval gating,
execution records, and no shell/unrestricted filesystem tools."""

import json
import os
import tempfile

import pytest

import assistant.db as db_module
from assistant import security
from assistant.db import get_db, init_db
from assistant import models
from assistant.tools import registry
from assistant.tools.registry import Tool, ToolRegistry, ToolResult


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
    # Permission model: user1 holds only the tools:read permission that
    # every registered test tool declares; everyone else is denied.
    monkeypatch.setattr(
        security, "_extra_grants", {"user1": {"assistant:tools:read"}}
    )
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
    security.grant("user1", "assistant:tasks:write")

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


def _echo_tool():
    def echo(*, user_id, message):
        return {"echo": message, "user": user_id}

    return Tool(
        name="echo",
        description="Echo a message back.",
        input_schema=None,
        func=echo,
        requires_approval=False,
        permission="assistant:tools:read",
    )


def test_permission_granted_execution_succeeds(fresh_db):
    """A user holding the tool's permission executes it normally."""
    registry.register(_echo_tool())
    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hi"}
    )
    assert result.ok is True
    assert result.result == {"echo": "hi", "user": "user1"}


def test_permission_missing_denied(fresh_db):
    """A user without the tool's permission is denied and audited."""
    registry.register(_echo_tool())
    result = registry.execute(
        user_id="user2", name="echo", arguments={"message": "hi"}
    )
    assert result.ok is False
    assert "Permission denied" in result.error
    assert result.approval_status == "denied"

    db = next(get_db())
    try:
        record = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user2", tool_name="echo")
            .one()
        )
        assert record.approval_status == "denied"
    finally:
        db.close()


def test_unknown_permission_denied(fresh_db):
    """A tool declaring a permission outside the user's grants is denied
    even though the user holds other permissions."""
    tool = _echo_tool()
    tool.permission = "assistant:nonexistent:do"
    registry.register(tool)
    result = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hi"}
    )
    assert result.ok is False
    assert "Permission denied" in result.error


def test_approval_cannot_override_missing_permission(fresh_db):
    """Revoking the permission after approval still denies execution and
    never consumes the approval."""
    security.grant("user1", "assistant:tools:read")
    tool = _echo_tool()
    tool.requires_approval = True
    registry.register(tool)

    pending = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hi"}
    )
    assert pending.approval_required is True
    assert registry.approve(pending.approval_id, "user1") is True

    security.revoke("user1", "assistant:tools:read")
    denied = registry.execute(
        user_id="user1", name="echo", arguments={"message": "hi"},
        approved=True,
    )
    assert denied.ok is False
    assert "Permission denied" in denied.error

    db = next(get_db())
    try:
        record = (
            db.query(models.ToolExecution)
            .filter_by(id=pending.approval_id)
            .one()
        )
        assert record.approval_status == "approved"
        assert record.execution_claimed_at is None
    finally:
        db.close()


def test_direct_unbound_call_cannot_bypass_permission(fresh_db):
    """Direct ``ToolRegistry.execute`` calls hit the same permission
    check as API/orchestrated execution."""
    registry.register(_echo_tool())
    result = ToolRegistry.execute(
        registry,
        user_id="intruder",
        name="echo",
        arguments={"message": "hi"},
    )
    assert result is not None
    assert result.ok is False
    assert "Permission denied" in result.error


def test_callable_receives_original_arguments(fresh_db):
    """Redaction applies to audit records only; the callable gets the
    original argument values."""
    captured: list[dict] = []

    def login(*, user_id, password):
        captured.append({"user_id": user_id, "password": password})
        return {"ok": True}

    registry.register(
        Tool(
            name="login",
            description="Capture args.",
            input_schema=None,
            func=login,
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    result = registry.execute(
        user_id="user1", name="login", arguments={"password": "hunter2"}
    )
    assert result.ok is True
    assert captured == [{"user_id": "user1", "password": "hunter2"}]


def test_nested_secrets_redacted_from_audit(fresh_db):
    """Passwords, tokens and API keys are redacted from stored inputs,
    including inside nested dicts and lists."""
    def accept(*, user_id, config):
        return {"ok": True}

    registry.register(
        Tool(
            name="accept",
            description="Accept config.",
            input_schema=None,
            func=accept,
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    registry.execute(
        user_id="user1",
        name="accept",
        arguments={
            "config": {
                "password": "hunter2",
                "api_key": "abcd1234efgh5678",
                "nested": {"access_token": "tok1234567890", "keep": "yes"},
                "tokens": ["tok_aaaaaaaaaaaa", "plain"],
            }
        },
    )

    db = next(get_db())
    try:
        record = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user1", tool_name="accept")
            .one()
        )
        stored = json.loads(record.inputs)
        assert stored["config"]["password"] == "[REDACTED]"
        assert stored["config"]["api_key"] == "[REDACTED]"
        assert stored["config"]["nested"]["access_token"] == "[REDACTED]"
        assert stored["config"]["nested"]["keep"] == "yes"
        # Key-based redaction removes the whole value under a sensitive
        # key ("tokens"), including non-secret list items.
        assert stored["config"]["tokens"] == "[REDACTED]"
    finally:
        db.close()


def test_secrets_redacted_from_audit_result(fresh_db):
    """Tool results are redacted in audit storage too."""
    registry.register(
        Tool(
            name="issue",
            description="Returns a token.",
            input_schema=None,
            func=lambda *, user_id: {"session_token": "tok1234567890"},
            requires_approval=False,
            permission="assistant:tools:read",
        )
    )

    result = registry.execute(user_id="user1", name="issue", arguments={})
    assert result.result == {"session_token": "tok1234567890"}

    db = next(get_db())
    try:
        record = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user1", tool_name="issue")
            .one()
        )
        assert json.loads(record.result) == {"session_token": "[REDACTED]"}
    finally:
        db.close()


def test_error_message_redacted_in_audit(fresh_db):
    """Exceptions carrying credentials do not leak them into the audit
    error column or the returned error."""

    def boom(*, user_id, password):
        raise RuntimeError(f"login failed for password={password}")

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
        user_id="user1", name="boom", arguments={"password": "hunter2"}
    )
    assert result.ok is False
    assert "hunter2" not in result.error
    assert "[REDACTED]" in result.error

    db = next(get_db())
    try:
        record = (
            db.query(models.ToolExecution)
            .filter_by(user_id="user1", tool_name="boom")
            .one()
        )
        assert "hunter2" not in record.error
    finally:
        db.close()


def test_no_shell_tool_registered(fresh_db):
    """Shell execution and unrestricted filesystem tools must never be
    registered in the assistant tool registry."""
    names = [t["name"] for t in registry.list_tools()]
    forbidden = {"shell", "exec", "run_command", "execute_command", "rm", "rmdir"}
    assert not (set(names) & forbidden), names

