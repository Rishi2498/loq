"""Regression: DAG/dependency validation inside the bounded correction path."""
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


def with_deps(plan, deps):
    plan = copy.deepcopy(plan)
    plan["phases"][0]["tasks"][0]["depends_on"] = list(deps)
    return plan


def test_valid_plan_valid_deps_succeeds(services):
    """Test 1: valid Pydantic plan + valid deps -> success, no correction."""
    services.llm.planner.return_value = json.dumps(BASE_PLAN)

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert updated.execution_plan is not None
    assert services.llm.planner.call_count == 1
    assert updated.metadata["planner"]["schema_correction"] is False


def test_stage_label_dependency_triggers_correction(services):
    """Test 2: depends_on repository_scan triggers the correction path."""
    bad = with_deps(BASE_PLAN, ["repository_scan"])
    good = with_deps(BASE_PLAN, [])
    services.llm.planner.side_effect = [json.dumps(bad), json.dumps(good)]

    updated = PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2
    assert updated.status == "planning_completed"
    assert updated.metadata["planner"]["schema_correction"] is True


def test_corrected_valid_deps_succeeds(services):
    """Test 3: correction returning valid deps -> success."""
    bad = with_deps(BASE_PLAN, ["repository_scan"])
    good = with_deps(BASE_PLAN, [])
    services.llm.planner.side_effect = [json.dumps(bad), json.dumps(good)]

    updated = PlannerAgent(services).execute(make_state())

    tasks = [
        t
        for ph in updated.execution_plan.phases
        for t in ph.tasks
        if t.id == "task_1"
    ]
    # Correction fixed the dangling label; the safety net then adds only
    # the legitimate workspace dependency.
    assert tasks and tasks[0].depends_on == ["task_workspace_scan"]
    assert updated.metadata["planner"]["schema_correction"] is True


def test_persistently_invalid_deps_fail_clearly(services):
    """Test 4: correction still invalid -> clear failure after one retry."""
    bad = with_deps(BASE_PLAN, ["repository_scan"])
    services.llm.planner.side_effect = [json.dumps(bad), json.dumps(bad)]

    with pytest.raises(ValueError, match="after one schema-correction attempt"):
        PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2


def test_empty_deps_valid(services):
    """Test 5: depends_on [] is valid."""
    services.llm.planner.return_value = json.dumps(with_deps(BASE_PLAN, []))

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert services.llm.planner.call_count == 1


def test_unknown_task_id_invalid(services):
    """Test 6: depends_on unknown id -> invalid, correction path engaged."""
    bad = with_deps(BASE_PLAN, ["does_not_exist"])
    services.llm.planner.side_effect = [json.dumps(bad), json.dumps(bad)]

    with pytest.raises(ValueError, match="after one schema-correction attempt"):
        PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2


def test_existing_valid_dag_unchanged(services):
    """Test 7: fully valid DAG passes through untouched (plus safety net)."""
    full = copy.deepcopy(BASE_PLAN)
    full["phases"][0]["tasks"] = [
        dict(BASE_TASK, **{"id": "task_ws", "agent": "Workspace"}),
        dict(BASE_TASK, **{"id": "task_1", "depends_on": ["task_ws"]}),
        dict(
            BASE_TASK,
            **{
                "id": "task_c",
                "agent": "Coder",
                "depends_on": ["task_1"],
                "required_files": ["main.py"],
            },
        ),
        dict(
            BASE_TASK,
            **{"id": "task_v", "agent": "Validator", "depends_on": ["task_c"]},
        ),
        dict(
            BASE_TASK,
            **{"id": "task_t", "agent": "Tester", "depends_on": ["task_v"]},
        ),
        dict(
            BASE_TASK,
            **{"id": "task_x", "agent": "Executor", "depends_on": ["task_t"]},
        ),
        dict(
            BASE_TASK,
            **{"id": "task_r", "agent": "Reviewer", "depends_on": ["task_x"]},
        ),
    ]
    services.llm.planner.return_value = json.dumps(full)

    updated = PlannerAgent(services).execute(make_state())

    got = {
        t.id: (t.agent, list(t.depends_on))
        for ph in updated.execution_plan.phases
        for t in ph.tasks
    }
    assert got["task_1"] == ("Planner", ["task_ws"])
    assert got["task_c"] == ("Coder", ["task_1"])
    assert got["task_r"] == ("Reviewer", ["task_x"])
    assert services.llm.planner.call_count == 1
    assert updated.metadata["planner"]["schema_correction"] is False
