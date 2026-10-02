from agents.reviewer_agent import ReviewerAgent
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState

state = AgentState()
state.status = "review_completed"
state.metadata = {"recovery_agent": None, "needs_fix": False}

router = WorkflowRouter()
next_agent = router.next_agent(state)
print(f"next_agent = {next_agent!r}")
print(f"status = {state.status!r}")
print(f"recovery_agent = {(state.metadata or {}).get('recovery_agent')!r}")
