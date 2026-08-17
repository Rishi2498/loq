from unittest.mock import patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent

from services.service_container import ServiceContainer


services = ServiceContainer()


def fake_llm(*args, **kwargs):
    return {
        "message": {
            "content": """
===== main.py =====
print("Hello from Mock LLM")
"""
        }
    }


@patch.object(
    MemoryAwareAgent,
    "invoke_llm",
    side_effect=fake_llm,
)
def test_reviewer(mock_llm, sample_state):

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
    # Reviewer
    # ---------------------------------------------------------

    reviewer = ReviewerAgent(services)

    state = reviewer.execute(state)

    # ---------------------------------------------------------
    # Assertions
    # ---------------------------------------------------------

    assert state.execution_report is not None

    assert state.review_report is not None

    assert state.status == "review_completed"

    assert mock_llm.called