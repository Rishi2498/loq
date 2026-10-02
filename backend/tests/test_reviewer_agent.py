import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent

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

REVIEW_JSON = json.dumps(
    {
        "root_cause": "No failures detected",
        "affected_files": [],
        "fix_strategy": "No fix required",
        "confidence": 0.95,
    }
)


def fake_reviewer_llm(*args, **kwargs):
    return SimpleNamespace(
        message=SimpleNamespace(content=REVIEW_JSON)
    )


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.llm.planner.return_value = json.dumps(MOCK_PLAN)
    container.llm.generate.return_value = 'print("Hello from Mock LLM")'
    try:
        from unittest.mock import MagicMock as _MM
        container.vector_memory = _MM()
        container.vector_memory.search_text.return_value = ""
    except Exception:
        pass
    return container


@patch.object(
    MemoryAwareAgent,
    "invoke_llm",
    side_effect=fake_reviewer_llm,
)
def test_reviewer(mock_invoke, services, sample_state):
    # ---------------------------------------------------------
    # Planner
    # ---------------------------------------------------------

    planner = PlannerAgent(services)

    state = planner.execute(sample_state)

    assert state.execution_plan is not None

    # ---------------------------------------------------------
    # Workspace
    # ---------------------------------------------------------

    workspace_task = None
    workspace_phase = None

    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == "Workspace":
                workspace_task = task
                workspace_phase = phase
                break

        if workspace_task:
            break

    assert workspace_task is not None

    state.current_phase = workspace_phase.phase
    state.current_task_id = workspace_task.id

    workspace = WorkspaceAgent(services)

    state = workspace.execute(state)

    # ---------------------------------------------------------
    # Coder
    # ---------------------------------------------------------

    coder_task = None
    coder_phase = None

    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == "Coder":
                coder_task = task
                coder_phase = phase
                break

        if coder_task:
            break

    assert coder_task is not None

    state.current_phase = coder_phase.phase
    state.current_task_id = coder_task.id

    coder = CoderAgent(services)

    state = coder.execute(state)

    assert len(state.generated_files) > 0

    # ---------------------------------------------------------
    # Executor
    # ---------------------------------------------------------

    executor_task = None
    executor_phase = None

    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == "Executor":
                executor_task = task
                executor_phase = phase
                break

        if executor_task:
            break

    assert executor_task is not None

    state.current_phase = executor_phase.phase
    state.current_task_id = executor_task.id

    executor = ExecutorAgent(services)

    state = executor.execute(state)

    # ---------------------------------------------------------
    # Reviewer (invoke_llm mocked at correct boundary for Reviewer)
    # ---------------------------------------------------------

    reviewer = ReviewerAgent(services)

    state = reviewer.execute(state)

    # ---------------------------------------------------------
    # Assertions
    # ---------------------------------------------------------

    assert state.execution_report is not None

    assert state.review_report is not None

    assert state.status == "workflow_completed"

    assert mock_invoke.called
