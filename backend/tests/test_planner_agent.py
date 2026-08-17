import json

import pytest

from agents.planner_agent import PlannerAgent
from services.service_container import ServiceContainer


@pytest.fixture
def services():
    return ServiceContainer()


def make_state():
    from models.agent_state import AgentState

    state = AgentState()
    state.user_request = "Create a simple FastAPI calculator API."
    state.status = "initialized"
    state.metadata = {
        "workspace": "workspace/test"
    }
    return state


def test_planner_sets_planning_completed(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    assert updated.status == "planning_completed"


def test_planner_creates_execution_plan(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    assert updated.execution_plan is not None
    assert len(updated.execution_plan.phases) > 0


def test_planner_creates_tasks(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    tasks = []

    for phase in updated.execution_plan.phases:
        tasks.extend(phase.tasks)

    assert len(tasks) > 0


def test_planner_task_has_required_fields(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    task = updated.execution_plan.phases[0].tasks[0]

    assert task.id
    assert task.title
    assert task.agent
    assert task.description
    assert task.objective
    assert task.priority
    assert task.complexity
    assert task.depends_on is not None
    assert task.required_context is not None
    assert task.required_files is not None
    assert task.required_tools is not None
    assert task.validation
    assert task.expected_output
    assert task.success_criteria


def test_planner_requires_repository_scan(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    assert updated.execution_plan.requires_repository_scan is True


def test_planner_does_not_generate_code(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    # Planner should create a plan, not generated source files.
    assert updated.generated_files == []


def test_planner_adds_workflow_history(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    assert len(updated.workflow_history) > 0

    last_step = updated.workflow_history[-1]

    assert last_step["agent"] == "Planner"
    assert last_step["status"] == "planning_completed"


def test_planner_plan_is_json_serializable(services):
    state = make_state()

    planner = PlannerAgent(services)

    updated = planner.execute(state)

    plan = updated.execution_plan

    if hasattr(plan, "model_dump"):
        data = plan.model_dump()
    else:
        data = plan.dict()

    encoded = json.dumps(data)

    assert encoded
    assert isinstance(data, dict)