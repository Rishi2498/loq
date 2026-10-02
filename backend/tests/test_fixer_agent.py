import pytest

from agents.fix_agent import FixerAgent
from services.service_container import ServiceContainer
from models.agent_state import AgentState


@pytest.fixture
def services():
    return ServiceContainer()


def make_state():
    state = AgentState()

    state.user_request = "Create a simple FastAPI calculator API."

    state.status = "review_completed"

    state.metadata = {
        "workspace": "workspace/test",
        "fix_context": {
            "root_cause": "Missing dependency",
            "affected_files": [],
            "fix_strategy": "Install missing dependency",
            "confidence": 0.95,
        },
    }

    return state


def test_fixer_sets_fixing_completed(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.status == "fixing_completed"


def test_fixer_transition_mode(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    # "transition_unverified" records that no report was available, so
    # the fix could not be verified (see test_phase2 truthfulness tests).
    assert updated.metadata["fixer_mode"] == "transition_unverified"


def test_fixer_requests_reexecution(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.metadata["needs_reexecution"] is True


def test_fixer_requests_review(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.metadata["review_required"] is True


def test_fixer_adds_workflow_history(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert len(updated.workflow_history) > 0

    last_step = updated.workflow_history[-1]

    assert last_step["agent"] == "Fixer"
    assert last_step["status"] == "fixing_completed"


def test_fixer_does_not_modify_files_in_transition_mode(services):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.fixed_files == []


def test_fixer_preserves_review_context(services):
    state = make_state()

    original_context = state.metadata["fix_context"].copy()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.metadata["fix_context"] == original_context