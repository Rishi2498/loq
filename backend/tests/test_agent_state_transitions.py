import json
from unittest.mock import MagicMock

import pytest

from models.agent_state import AgentState
from agents.planner_agent import PlannerAgent
from agents.coder_agent import CoderAgent
from agents.reviewer_agent import ReviewerAgent
from agents.fix_agent import FixerAgent
from services.service_container import ServiceContainer

MOCK_PLAN = {
    "request_type": "create_project",
    "summary": "Build hello world API",
    "goal": "Hello world API",
    "overall_complexity": "medium",
    "estimated_duration": "1 hour",
    "requires_memory": True,
    "requires_browser": False,
    "requires_repository_scan": True,
    "requires_existing_code": False,
    "missing_information": [],
    "assumptions": [],
    "risks": [],
    "phases": [
        {
            "phase": 1,
            "name": "Planning",
            "tasks": [
                {
                    "id": "task_1",
                    "title": "Define requirements",
                    "description": "Define specs",
                    "objective": "Specs",
                    "agent": "Planner",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": [],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "specs",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                }
            ],
        }
    ],
}


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.llm.planner.return_value = json.dumps(MOCK_PLAN)
    container.llm.generate.return_value = 'print("hello")'
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    return container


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
