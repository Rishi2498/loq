from collaboration.collaboration_engine import CollaborationEngine
from models.agent_state import AgentState
from models.retry_info import RetryInfo


class LoqAIBackend:

    def __init__(self):
        self.engine = CollaborationEngine()

    def run(self, prompt: str):

        state = AgentState(
            user_request=prompt,
            metadata={
                "workspace": "workspace"
            },
            retry_info=RetryInfo(),
        )

        result = self.engine.run(state)

        return result