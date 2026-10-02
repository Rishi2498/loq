"""Regression: phase/task fragments must be rejected, never manufactured."""
import copy
import json
from unittest.mock import MagicMock

import pytest

from agents.planner_agent import PlannerAgent
from models.agent_state import AgentState
from services.service_container import ServiceContainer

BASE_TASK = {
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

BASE_PLAN = {
    "request_type": "create_project",
    "summary": "Create calculator",
    "goal": "Calculator app",
    "overall_complexity": "medium",
    "estimated_duration": "2 hours",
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
            "tasks": [copy.deepcopy(BASE_TASK)],
        }
    ],
}

PHASE_FRAGMENT = {
    "phase": "Repository Discovery",
    "agent": "Workspace",
    "tasks": [
        {"task": "Scan the workspace", "description": "Verify empty workspace."}
    ],
}


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    container.vector_memory.remember_execution_plan.return_value = None
    container.memory_retriever = MagicMock()
    container.memory_retriever.build_memory_package.return_value = {
        "query": "test",
        "repository_summary": "",
        "relevant_files": [],
        "relevant_chunks": [],
        "statistics": {"files": 0, "chunks": 0},
    }
    container.repository_context = MagicMock()
    container.repository_context.build_for_agent.return_value = "# Planner Context"
    return container


def make_state():
    state = AgentState()
    state.user_request = "Create a calculator"
    state.status = "initialized"
    state.metadata = {"workspace": "workspace/test"}
    return state


def test_complete_valid_plan_accepted(services):
    services.llm.planner.return_value = json.dumps(BASE_PLAN)

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert updated.execution_plan is not None
    assert updated.execution_plan.request_type == "create_project"
    assert services.llm.planner.call_count == 1


def test_phase_fragment_rejected_and_corrected(services):
    services.llm.planner.side_effect = [
        json.dumps(PHASE_FRAGMENT),
        json.dumps(BASE_PLAN),
    ]

    updated = PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2
    assert updated.status == "planning_completed"
    assert updated.execution_plan.request_type == "create_project"
    assert updated.metadata["planner"]["schema_correction"] is True
    # The fragment was rejected, not converted: no phantom task content.
    ids = {
        t.id
        for ph in updated.execution_plan.phases
        for t in ph.tasks
    }
    assert "task_1" in ids


def test_fragment_correction_mentions_complete_plan(services):
    services.llm.planner.side_effect = [
        json.dumps(PHASE_FRAGMENT),
        json.dumps(BASE_PLAN),
    ]

    PlannerAgent(services).execute(make_state())

    correction_kwargs = services.llm.planner.call_args_list[1][1]
    assert "COMPLETE ExecutionPlan" in correction_kwargs["system_prompt"]
    assert "fragment" in correction_kwargs["system_prompt"].lower()


def test_second_fragment_fails_clearly(services):
    services.llm.planner.side_effect = [
        json.dumps(PHASE_FRAGMENT),
        json.dumps(PHASE_FRAGMENT),
    ]

    with pytest.raises(ValueError):
        PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2


def test_valid_task_id_chain_passes(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["tasks"].append(
        dict(
            BASE_TASK,
            **{
                "id": "task_2",
                "agent": "Coder",
                "depends_on": ["task_1"],
                "required_files": ["main.py"],
            },
        )
    )
    services.llm.planner.return_value = json.dumps(plan)

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert services.llm.planner.call_count == 1


def test_unknown_dependency_triggers_semantic_path(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["tasks"][0]["depends_on"] = ["task_9"]
    services.llm.planner.side_effect = [json.dumps(plan), json.dumps(plan)]

    with pytest.raises(ValueError, match="after one schema-correction attempt"):
        PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2
