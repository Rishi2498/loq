from unittest.mock import patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent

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
def test_executor(mock_llm, sample_state):

    print("Starting Planner")

    planner = PlannerAgent(services)
    sample_state = planner.execute(sample_state)

    print("Planner Finished")

    first_phase = sample_state.execution_plan.phases[0]

    sample_state.current_phase = first_phase.phase
    sample_state.current_task_id = first_phase.tasks[0].id

    print("Starting Coder")

    coder = CoderAgent(services)
    sample_state = coder.execute(sample_state)

    print("Coder Finished")

    print("Starting Executor")

    executor = ExecutorAgent(services)
    state = executor.execute(sample_state)

    print("Executor Finished")

    assert state.execution_report is not None

    assert mock_llm.called