import pytest

from collaboration.collaboration_engine import CollaborationEngine

from models.agent_state import AgentState
from models.retry_info import RetryInfo


@pytest.mark.integration
@pytest.mark.skip(
    reason=(
        "Full-system integration requires real models and a long "
        "engine run (>5 min, hangs normal suite). Run explicitly with: "
        "pytest tests/test_full_system.py -vv"
    )
)
def test_full_system(tmp_path):

    engine = CollaborationEngine()

    state = AgentState(
        user_request="Create a calculator",
        metadata={
            "workspace": str(tmp_path),
        },
        retry_info=RetryInfo(),
    )

    result = engine.run(state)

    assert result.status is not None
    assert result.generated_files is not None
