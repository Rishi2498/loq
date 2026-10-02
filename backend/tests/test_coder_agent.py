import json
from unittest.mock import MagicMock

import pytest

from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent

from services.service_container import ServiceContainer


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    mock_plan = {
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
    container.llm.planner.return_value = json.dumps(mock_plan)
    # Coder path uses services.llm.generate -> return raw code
    container.llm.generate.return_value = 'print("Hello from Mock LLM")'
    try:
        from unittest.mock import MagicMock as _MM
        container.vector_memory = _MM()
        container.vector_memory.search_text.return_value = ""
    except Exception:
        pass
    return container


def test_coder(services, sample_state):
    # ---------------------------------------------------------
    # 1. Planner (mocked LLM, safety net adds Workspace+Coder+...)
    # ---------------------------------------------------------

    planner = PlannerAgent(services)

    state = planner.execute(sample_state)

    assert state.execution_plan is not None

    # ---------------------------------------------------------
    # 2. Workspace discovery
    # ---------------------------------------------------------

    workspace_task = None

    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == "Workspace":
                workspace_task = task
                break
        if workspace_task:
            break

    assert workspace_task is not None

    state.current_phase = phase.phase
    state.current_task_id = workspace_task.id

    workspace = WorkspaceAgent(services)

    state = workspace.execute(state)

    # ---------------------------------------------------------
    # 3. Find Coder task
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

    assert coder_task is not None, (
        "Planner did not create a Coder task."
    )

    state.current_phase = coder_phase.phase
    state.current_task_id = coder_task.id

    # ---------------------------------------------------------
    # 4. Coder (mocked generate)
    # ---------------------------------------------------------

    coder = CoderAgent(services)

    state = coder.execute(state)

    # ---------------------------------------------------------
    # 5. Assertions
    # ---------------------------------------------------------

    assert services.llm.generate.called

    assert state.status == "coding_completed"

    assert len(state.generated_files) > 0
