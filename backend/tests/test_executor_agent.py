import json
from unittest.mock import MagicMock

import pytest

from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent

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
    container.llm.generate.return_value = 'print("Hello from Mock LLM")'
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    return container


def find_task(state, agent_name):
    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == agent_name:
                return task, phase
    return None, None


def test_executor(services, sample_state):
    print("Starting Planner")

    planner = PlannerAgent(services)
    sample_state = planner.execute(sample_state)

    print("Planner Finished")

    workspace_task, workspace_phase = find_task(sample_state, "Workspace")
    assert workspace_task is not None
    sample_state.current_phase = workspace_phase.phase
    sample_state.current_task_id = workspace_task.id

    print("Starting Workspace")
    workspace = WorkspaceAgent(services)
    sample_state = workspace.execute(sample_state)
    print("Workspace Finished")

    coder_task, coder_phase = find_task(sample_state, "Coder")
    assert coder_task is not None
    sample_state.current_phase = coder_phase.phase
    sample_state.current_task_id = coder_task.id

    print("Starting Coder")

    coder = CoderAgent(services)
    sample_state = coder.execute(sample_state)

    print("Coder Finished")

    print("Starting Executor")

    executor = ExecutorAgent(services)
    state = executor.execute(sample_state)

    print("Executor Finished")

    assert state.execution_report is not None

    assert services.llm.generate.called
