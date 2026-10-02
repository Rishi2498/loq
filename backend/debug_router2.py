import sys
sys.path.insert(0, r'C:\Users\rishikesh\loqai\backend')

import tests.test_execution_report_contract as tc
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent
from unittest.mock import patch
from collaboration.workflow_router import WorkflowRouter
from collaboration.execution_controller import ExecutionController
from services.service_container import ServiceContainer
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase, Task
import json

# Create a minimal service container
services = tc.ServiceContainer()
services.llm = None  # Disable LLM calls
services.embedder = None

# Patch the router to add debug logging
original_next_agent = WorkflowRouter.next_agent

def debug_next_agent(self, state):
    print(f"=== next_agent called ===")
    print(f"state.status = {state.status!r}")
    print(f"state.current_agent = {getattr(state, 'current_agent', 'N/A')!r}")
    print(f"state.metadata.get('recovery_agent') = {(state.metadata or {}).get('recovery_agent')!r}")
    print(f"state.metadata.get('needs_fix') = {(state.metadata or {}).get('needs_fix')!r}")
    print(f"state.metadata.get('fix_strategy') = {(state.metadata or {}).get('fix_strategy')!r}")
    print(f"state.execution_plan = {state.execution_plan is not None!r}")
    
    # Call original
    result = original_next_agent(self, state)
    print(f"router.next_agent returns = {result!r}")
    print(f"=== end next_agent ===")
    return result

WorkflowRouter.next_agent = debug_next_agent

# Now run the test pipeline
planner = PlannerAgent(services)
state = planner.execute(tc.sample_state)

print(f"After planner: status={state.status!r}")

for phase in state.execution_plan.phases:
    for task in phase.tasks:
        if task.agent == "Workspace":
            state.current_phase = phase.phase
            state.current_task_id = task.id
            break
state = WorkspaceAgent(services).execute(state)

for phase in state.execution_plan.phases:
    for task in phase.tasks:
        if task.agent == "Coder":
            state.current_phase = phase.phase
            state.current_task_id = task.id
            break
state = CoderAgent(services).execute(state)

executor_task, executor_phase = tc.find_task(state, "Executor")
state.current_phase = executor_phase.phase
state.current_task_id = executor_task.id

executor = ExecutorAgent(services)
state = executor.execute(state)

print(f"After executor: status={state.status!r}, recovery_agent={state.metadata.get('recovery_agent')!r}")

# Now run reviewer with no fix required
review_json = json.dumps({
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.95,
})

with patch.object(tc.MemoryAwareAgent, "invoke_llm", side_effect=tc.fake_reviewer_llm):
    reviewer = ReviewerAgent(services)
    state = reviewer.execute(state)

print(f"After reviewer: status={state.status!r}")
print(f"After reviewer: recovery_agent={state.metadata.get('recovery_agent')!r}")
print(f"After reviewer: needs_fix={state.metadata.get('needs_fix')!r}")

# Now check router
router = WorkflowRouter()
next_agent = router.next_agent(state)
print(f"Final: Router next_agent = {next_agent!r}")
print(f"Final: state.status = {state.status!r}")