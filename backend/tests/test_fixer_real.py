from unittest.mock import patch

from agents.fix_agent import FixerAgent
from agents.memory_aware_agent import MemoryAwareAgent
from services.service_container import ServiceContainer
from models.agent_state import AgentState


services = ServiceContainer()


def fake_llm(*args, **kwargs):
    return {
        "message": {
            "content": """
{
    "files": [
        {
            "path": "main.py",
            "content": "print('fixed')"
        }
    ]
}
"""
        }
    }


def make_state():
    state = AgentState()

    state.user_request = "Fix the application."

    state.status = "review_completed"

    state.metadata = {
        "workspace": "workspace/test"
    }

    state.generated_files = [
        "main.py"
    ]

    state.review_report = {
        "root_cause": "Incorrect implementation",
        "fix_strategy": "Replace incorrect implementation",
        "confidence": 0.95,
        "affected_files": [
            "main.py"
        ],
    }

    # Fake execution report.
    #
    # Adjust the fields if your ExecutionReport model
    # requires additional values.
    state.execution_report = {
        "stdout": "",
        "stderr": "Runtime error",
    }

    return state


@patch.object(
    MemoryAwareAgent,
    "invoke_llm",
    side_effect=fake_llm,
)
def test_fixer_generates_fix(mock_llm):
    state = make_state()

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert mock_llm.called
    assert updated.status == "fixing_completed"
    assert len(updated.fixed_files) > 0