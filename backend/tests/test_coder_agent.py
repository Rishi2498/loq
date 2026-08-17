from unittest.mock import patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent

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
def test_coder(mock_llm, sample_state):

    # ---------------------------------------------------------
    # 1. Planner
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
    # 4. Coder
    # ---------------------------------------------------------

    coder = CoderAgent(services)

    state = coder.execute(state)

    # ---------------------------------------------------------
    # 5. Assertions
    # ---------------------------------------------------------

    assert mock_llm.called

    assert state.status == "coding_completed"

    assert len(state.generated_files) > 0