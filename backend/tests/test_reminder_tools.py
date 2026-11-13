"""Reminder tools through the typed registry (Phase 4A).

Covers permission enforcement, approval gating, ownership isolation,
audit recording and secret redaction for the reminder tools.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

import assistant.db as db_module
import assistant.security as security
from assistant import models
from assistant.db import get_db, init_db
from assistant.tools import registry as tool_registry


@pytest.fixture
def fresh_db(monkeypatch):
    import os
    import tempfile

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
    db_module._engine = None
    db_module._SessionLocal = None
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def owner(monkeypatch):
    """user1 holds every canonical permission (owner), user2 none."""
    monkeypatch.setattr(
        db_module.settings, "ASSISTANT_OWNER_IDS", "user1", raising=False
    )
    # _extra_grants survives between tests; clear runtime grants.
    monkeypatch.setattr(security, "_extra_grants", {})
    return "user1"


FUTURE = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
NOW = datetime.now(timezone.utc)


def _create_approved(owner_id="user1", **overrides):
    args = {"title": "Call the client", "due_at": FUTURE}
    args.update(overrides)
    first = tool_registry.execute(owner_id, "reminder_create", args)
    assert first.approval_required is True
    approved = tool_registry.approve(first.approval_id, owner_id)
    assert approved is True
    return tool_registry.execute(owner_id, "reminder_create", args, approved=True)


def _db_rows():
    db = next(get_db())
    try:
        return db.query(models.ToolExecution).all()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Create (approval flow)
# ---------------------------------------------------------------------------

def test_create_requires_approval_then_succeeds(owner, fresh_db):
    result = _create_approved()
    assert result.ok is True
    assert result.result["status"] == "scheduled"
    assert result.result["due_at"]


def test_create_rejects_past_time(owner, fresh_db):
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    result = tool_registry.execute(
        owner, "reminder_create", {"title": "old", "due_at": past}
    )
    assert result.ok is False
    assert "future" in result.error


def test_create_rejects_unparseable_time(owner, fresh_db):
    result = tool_registry.execute(
        owner, "reminder_create", {"title": "x", "due_at": "tomorrow morning"}
    )
    assert result.ok is False
    assert "Could not understand" in result.error


def test_create_audited_and_inputs_redacted(owner, fresh_db):
    _create_approved(api_key="super-secret-value")
    rows = [r for r in _db_rows() if r.tool_name == "reminder_create"]
    assert rows, "expected audit rows for reminder_create"
    inputs = rows[-1].inputs
    assert "super-secret-value" not in inputs
    assert "Call the client" in inputs


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------

def test_permission_enforcement(owner, fresh_db, monkeypatch):
    security.grant("user2", "assistant:tasks:write")  # unrelated permission
    result = tool_registry.execute(
        "user2", "reminder_create", {"title": "x", "due_at": FUTURE}
    )
    assert result.ok is False
    assert "Permission denied" in result.error
    assert "assistant:reminders:write" in result.error


def test_owner_holds_reminder_permissions(owner, fresh_db):
    assert security.has_permission("user1", "assistant:reminders:read")
    assert security.has_permission("user1", "assistant:reminders:write")


def test_runtime_grant_enables_tool(owner, fresh_db):
    security.grant("user2", "assistant:reminders:read")
    result = tool_registry.execute("user2", "reminder_list", {})
    assert result.ok is True
    assert result.result["reminders"] == []


# ---------------------------------------------------------------------------
# List / get / complete / snooze / cancel
# ---------------------------------------------------------------------------

def test_list_and_get(owner, fresh_db):
    created = _create_approved()
    reminder_id = created.result["id"]

    listed = tool_registry.execute(owner, "reminder_list", {})
    assert listed.ok is True
    assert any(r["id"] == reminder_id for r in listed.result["reminders"])

    got = tool_registry.execute(owner, "reminder_get", {"reminder_id": reminder_id})
    assert got.ok is True
    assert got.result["title"] == "Call the client"

    missing = tool_registry.execute(owner, "reminder_get", {"reminder_id": "nope"})
    assert missing.ok is True
    assert missing.result == {"error": "reminder not found"}


def test_complete_snooze_cancel_flow(owner, fresh_db):
    created = _create_approved()
    reminder_id = created.result["id"]

    snooze_pending = tool_registry.execute(
        owner, "reminder_snooze", {"reminder_id": reminder_id, "minutes": 15},
    )
    assert snooze_pending.approval_required is True
    assert tool_registry.approve(snooze_pending.approval_id, owner) is True
    snoozed = tool_registry.execute(
        owner, "reminder_snooze", {"reminder_id": reminder_id, "minutes": 15},
        approved=True,
    )
    assert snoozed.ok is True
    assert snoozed.result["status"] == "snoozed"

    complete_pending = tool_registry.execute(
        owner, "reminder_complete", {"reminder_id": reminder_id},
    )
    assert complete_pending.approval_required is True
    assert tool_registry.approve(complete_pending.approval_id, owner) is True
    completed = tool_registry.execute(
        owner, "reminder_complete", {"reminder_id": reminder_id}, approved=True
    )
    assert completed.ok is True
    assert completed.result["status"] == "completed"


def test_write_actions_require_approval(owner, fresh_db):
    created = _create_approved()
    reminder_id = created.result["id"]
    for name, args in (
        ("reminder_complete", {"reminder_id": reminder_id}),
        ("reminder_snooze", {"reminder_id": reminder_id, "minutes": 5}),
        ("reminder_cancel", {"reminder_id": reminder_id}),
    ):
        result = tool_registry.execute(owner, name, args)
        assert result.approval_required is True, name


def test_ownership_isolation_via_tools(owner, fresh_db):
    created = _create_approved()
    reminder_id = created.result["id"]
    security.grant("user2", "assistant:reminders:write")
    args = {"reminder_id": reminder_id, "minutes": 5}
    pending = tool_registry.execute("user2", "reminder_snooze", args)
    assert pending.approval_required is True
    assert tool_registry.approve(pending.approval_id, "user2") is True
    snoozed = tool_registry.execute(
        "user2", "reminder_snooze", args, approved=True,
    )
    assert snoozed.ok is True
    assert snoozed.result == {"error": "reminder not found"}


def test_error_redaction_in_audit(owner, fresh_db, monkeypatch):
    monkeypatch.setattr(
        "assistant.tools.reminder_tools.crud.create_reminder",
        lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("auth failed with password=hunter2")
        ),
    )
    args = {"title": "x", "due_at": FUTURE}
    pending = tool_registry.execute(owner, "reminder_create", args)
    assert pending.approval_required is True
    assert tool_registry.approve(pending.approval_id, owner) is True
    result = tool_registry.execute(
        owner, "reminder_create", args, approved=True
    )
    assert result.ok is False
    assert "hunter2" not in result.error
    assert "[REDACTED]" in result.error


def test_reminder_id_is_unique_uuid(owner, fresh_db):
    first = _create_approved(title="one")
    second = _create_approved(title="two")
    assert first.result["id"] != second.result["id"]
