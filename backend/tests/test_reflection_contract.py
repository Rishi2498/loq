from types import SimpleNamespace
from unittest.mock import MagicMock

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState


def make_agent(name="Coder"):
    services = SimpleNamespace(
        llm=MagicMock(),
        semantic_search=MagicMock(),
        memory_retriever=MagicMock(),
        repository_context=MagicMock(),
        vector_memory=None,
        prompts=MagicMock(),
        parser=MagicMock(),
        validator=MagicMock(),
        files=MagicMock(),
        embedding_provider=None,
        embedding_service=None,
        vector_store=None,
        workspace=None,
    )
    # Use CoderAgent-independent base via __new__ to avoid heavy init? Use real init with mocks.
    agent = MemoryAwareAgent.__new__(MemoryAwareAgent)
    from agents.base_agent import BaseAgent
    BaseAgent.__init__(agent, name, services)
    # Replicate MemoryAwareAgent.__init__ minimal wiring
    agent.services = services
    agent.llm = services.llm
    agent.semantic_search = services.semantic_search
    agent.memory_retriever = services.memory_retriever
    agent.repository_context = services.repository_context
    agent.vector_memory = None
    agent.context_builder = services.repository_context
    return agent


def make_state():
    s = AgentState()
    s.user_request = "x"
    s.metadata = {}
    return s


def test_finish_reflection_accepts_notes():
    agent = make_agent("Coder")
    state = make_state()
    agent.start_reflection(state)
    agent.finish_reflection(state, success=True, notes="Coder completed successfully.")
    info = state.metadata["reflection"]["Coder"]
    assert info["success"] is True
    assert info["notes"] == "Coder completed successfully."


def test_finish_reflection_without_notes_preserves_behavior():
    agent = make_agent("Coder")
    state = make_state()
    agent.start_reflection(state)
    agent.finish_reflection(state, success=True)
    info = state.metadata["reflection"]["Coder"]
    assert info["success"] is True
    assert "notes" not in info
    assert info["error"] is None
