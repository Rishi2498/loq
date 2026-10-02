import sys
sys.path.insert(0, r'C:\Users\rishikesh\loqai\backend')

from tests.test_execution_report_contract import sample_state, fake_reviewer_llm, find_task
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent
from unittest.mock import patch
from collaboration.workflow_router import WorkflowRouter
import json

# Use the fixture
services = sample_state  # This creates an AgentState

# Run pipeline to executor
planner = PlannerAgent(services)
state = planner.execute(sample_state)

# Actually, sample_state is already an AgentState, let me just use it directly
# Let me re-create the test properly

# The sample_state fixture creates a fresh state each time
# Let me just use the test approach

# Actually, looking at the test, it runs the full pipeline. Let me just run the test with more debug output.
# But first, let me understand the structure better.

print("sample_state type:", type(sample_state))
print("sample_state.status:", sample_state.status if hasattr(sample_state, 'status') else 'N/A')