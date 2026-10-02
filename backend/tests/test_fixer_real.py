from pathlib import Path
from unittest.mock import patch

from agents.fix_agent import FixerAgent
from agents.memory_aware_agent import MemoryAwareAgent
from services.service_container import ServiceContainer
from models.agent_state import AgentState
from models.execution_report import ExecutionReport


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


def make_state(workspace: Path):
    from models.project_context import ProjectContext

    # Test setup creates the file the Fixer is supposed to repair.
    (workspace / "main.py").write_text("print('broken')", encoding="utf-8")

    state = AgentState()
    state.project_context = ProjectContext(
        framework="unknown",
        language="python",
        root=str(workspace),
        files=["main.py"],
    )

    state.user_request = "Fix the application."

    state.status = "review_completed"

    state.metadata = {
        "workspace": str(workspace)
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
    exec_report = ExecutionReport(
        success=False,
        stderr="Runtime error",
    )
    exec_report.add_error("Runtime error")
    state.execution_report = exec_report

    return state


@patch.object(
    MemoryAwareAgent,
    "invoke_llm",
    side_effect=fake_llm,
)
def test_fixer_generates_fix(mock_llm, tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = make_state(workspace)

    fixer = FixerAgent(services)

    updated = fixer.execute(state)

    assert mock_llm.called
    assert updated.status == "fixing_completed"
    assert len(updated.fixed_files) > 0
