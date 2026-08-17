from collaboration.collaboration_engine import CollaborationEngine

from models.agent_state import AgentState
from models.retry_info import RetryInfo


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