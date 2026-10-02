"""Regression tests: scheduled Planner tasks must NOT replace the active plan.

Guards against the Workspace <-> Planner plan-reset livelock.
"""
import json
from unittest.mock import MagicMock

import pytest

from agents.planner_agent import PlannerAgent
from collaboration.task_scheduler import TaskScheduler
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase
from models.task import Task
from services.service_container import ServiceContainer

MOCK_PLAN = {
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


def make_task(task_id, agent, status="pending", depends_on=None):
    return Task(
        id=task_id,
        title=f"{agent} work",
        description="d",
        objective="o",
        agent=agent,
        priority="High",
        complexity="Medium",
        estimated_duration="5m",
        depends_on=list(depends_on or []),
        required_context=[],
        required_files=["main.py"] if agent == "Coder" else [],
        required_tools=[],
        validation="v",
        expected_output="e",
        failure_recovery="f",
        success_criteria="s",
        status=status,
    )


def make_state_with_plan():
    plan = ExecutionPlan(
        request_type="create_project",
        summary="s",
        goal="g",
        overall_complexity="medium",
        estimated_duration="1h",
        requires_memory=True,
        requires_browser=False,
        requires_repository_scan=True,
        requires_existing_code=False,
        missing_information=[],
        assumptions=[],
        risks=[],
        phases=[
            Phase(
                phase=1,
                name="Build",
                tasks=[
                    make_task("task_ws", "Workspace", status="completed"),
                    make_task("task_p", "Planner", depends_on=["task_ws"]),
                    make_task("task_c", "Coder", depends_on=["task_p"]),
                ],
            )
        ],
    )
    state = AgentState()
    state.user_request = "Create a calculator"
    state.status = "workspace_analyzed"
    state.metadata = {"workspace": "workspace/test"}
    state.execution_plan = plan
    state.current_task_id = "task_p"
    return state


def test_existing_plan_is_preserved(services):
    """Test 1: scheduled Planner execution keeps the authoritative plan."""
    state = make_state_with_plan()
    original_plan = state.execution_plan

    updated = PlannerAgent(services).execute(state)

    assert updated.execution_plan is original_plan
    by_id = {t.id: t for ph in updated.execution_plan.phases for t in ph.tasks}
    assert by_id["task_ws"].status == "completed"
    assert by_id["task_p"].status == "pending"
    assert by_id["task_c"].status == "pending"


def test_no_llm_call_for_scheduled_planner_task(services):
    """Test 2: scheduled Planner step never invokes the Planner LLM."""
    state = make_state_with_plan()

    PlannerAgent(services).execute(state)

    assert services.llm.planner.called is False


def test_initial_planning_still_plans(services):
    """Test 3: with no plan, Planner still calls the LLM and builds a DAG."""
    state = AgentState()
    state.user_request = "Create a calculator"
    state.status = "initialized"
    state.metadata = {"workspace": "workspace/test"}

    updated = PlannerAgent(services).execute(state)

    assert services.llm.planner.called is True
    assert updated.execution_plan is not None
    assert updated.status == "planning_completed"
    agents = {
        t.agent
        for ph in updated.execution_plan.phases
        for t in ph.tasks
    }
    assert "Workspace" in agents
    assert "Coder" in agents


def test_coder_reachable_after_planner_task(services):
    """Test 4: completing the Planner task makes the Coder task next."""
    state = make_state_with_plan()
    scheduler = TaskScheduler()

    assert scheduler.next_task(state).id == "task_p"

    PlannerAgent(services).execute(state)

    # Controller path: mark the exact Planner task completed.
    planner_task = next(
        t
        for ph in state.execution_plan.phases
        for t in ph.tasks
        if t.id == "task_p"
    )
    scheduler.mark_completed(planner_task)

    nxt = scheduler.next_task(state)
    assert nxt is not None
    assert nxt.id == "task_c"
    assert nxt.agent == "Coder"
