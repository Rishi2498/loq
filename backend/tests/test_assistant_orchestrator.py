"""Assistant orchestrator routing tests.

Verifies that developer-intent requests reach the existing Developer
Mode path (CollaborationEngine) while personal-intent requests reach the
Personal Assistant path (LLMService + session history), and that the
CollaborationEngine is never invoked for normal personal conversation.
"""

from unittest.mock import MagicMock, patch

import pytest

import assistant.db as db_module
from assistant.db import get_db, init_db
from assistant.orchestrator import AssistantOrchestrator
from assistant.modes.developer_mode import DeveloperMode
from assistant.modes.personal_mode import PersonalMode
from assistant.planning import ToolPlan, ToolPlanStep


def _empty_plan():
    return ToolPlan(
        intent="conversation",
        explanation="No tools needed.",
        steps=[],
    )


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
    os.unlink(path)

def test_developer_intent_routes_to_collaboration_engine(fresh_db):
    """Build/fix/review requests route to Developer Mode."""
    orchestrator = AssistantOrchestrator()

    with patch.object(DeveloperMode, "handle", return_value={"status": "ok"}) as dev_handle, patch.object(
        PersonalMode, "handle"
    ) as personal_handle:
        db = next(get_db())
        try:
            orchestrator.route(
                user_id="user1",
                message="Build a FastAPI hello world app",
                db=db,
            )
        finally:
            db.close()

    dev_handle.assert_called_once()
    personal_handle.assert_not_called()


def test_personal_intent_routes_to_llm_not_engine(fresh_db):
    """General conversation routes to Personal Mode and never touches
    the CollaborationEngine."""
    orchestrator = AssistantOrchestrator()

    fake_llm = MagicMock()
    fake_llm.generate.return_value = "Hello! I am LOQ, your personal assistant."

    with patch.object(DeveloperMode, "handle") as dev_handle, patch.object(
        PersonalMode, "handle", return_value={
            "message": "Hello! I am LOQ.",
            "session_id": "s1",
            "mode": "personal",
            "intent": "personal_chat",
        }
    ) as personal_handle, patch(
        "services.service_container.get_services"
    ) as get_services, patch(
        "assistant.planning.ToolPlanningService.plan", return_value=_empty_plan()
    ):
        services = MagicMock()
        services.llm = fake_llm
        get_services.return_value = services

        db = next(get_db())
        try:
            result = orchestrator.route(
                user_id="user1",
                message="Hello, how are you?",
                db=db,
            )
        finally:
            db.close()

    personal_handle.assert_called_once()
    dev_handle.assert_not_called()
    assert result["intent"] == "personal_chat"
    assert result["mode"] == "personal"


def test_forced_developer_mode_ignores_intent(fresh_db):
    orchestrator = AssistantOrchestrator()
    with patch.object(DeveloperMode, "handle", return_value={"status": "ok"}) as dev_handle, patch.object(
        PersonalMode, "handle"
    ) as personal_handle:
        db = next(get_db())
        try:
            orchestrator.route(
                user_id="user1", message="Hello", mode="developer", db=db
            )
        finally:
            db.close()
    dev_handle.assert_called_once()
    personal_handle.assert_not_called()


def test_forced_personal_mode_ignores_intent(fresh_db):
    orchestrator = AssistantOrchestrator()
    fake_llm = MagicMock()
    fake_llm.generate.return_value = "reply"
    with patch.object(DeveloperMode, "handle") as dev_handle, patch.object(
        PersonalMode, "handle", return_value={
            "message": "reply", "session_id": "s1", "mode": "personal",
            "intent": "personal_chat",
        }
    ) as personal_handle, patch(
        "services.service_container.get_services"
    ) as get_services, patch(
        "assistant.planning.ToolPlanningService.plan", return_value=_empty_plan()
    ):
        services = MagicMock()
        services.llm = fake_llm
        get_services.return_value = services
        db = next(get_db())
        try:
            orchestrator.route(
                user_id="user1", message="Build an app", mode="personal", db=db
            )
        finally:
            db.close()
    personal_handle.assert_called_once()
    dev_handle.assert_not_called()

