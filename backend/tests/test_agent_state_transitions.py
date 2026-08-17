import pytest

from models.agent_state import AgentState
from agents.planner_agent import PlannerAgent
from agents.coder_agent import CoderAgent
from agents.reviewer_agent import ReviewerAgent
from agents.fix_agent import FixerAgent
from services.agent_services import AgentServices


@pytest.fixture
def services():
    return AgentServices()


def make_state():
    state = AgentState()
    state.user_request = "Build a simple FastAPI hello world API."
    state.status = "initialized"
    state.metadata = {"workspace": "workspace/test"}
    return state


def test_planner_sets_planning_completed(services):
    state = make_state()
    planner = PlannerAgent(services)

    updated = planner.execute(state)

    assert updated.status == "planning_completed"


def test_coder_sets_coding_completed(services):
    state = make_state()

    # Simulate planner output
    state.status = "planning_completed"

    coder = CoderAgent(services)

    updated = coder.execute(state)

    assert updated.status == "coding_completed"


def test_fixer_sets_fixing_completed(services):
    state = make_state()
    state.status = "review_completed"
    state.metadata["fix_context"] = {
        "root_cause": "Missing dependency",
        "affected_files": [],
        "fix_strategy": "Install dependency",
        "confidence": 0.95,
    }

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert updated.status == "fixing_completed"