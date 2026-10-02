"""Debug the test_successful_review_does_not_schedule_fixer failure."""
import sys
sys.path.insert(0, r'C:\Users\rishikesh\loqai\backend')

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_report import ExecutionReport, ExecutionError
from services.service_container import ServiceContainer


def make_state(workspace):
    services = ServiceContainer()
    services.framework_detector = MagicMock()
    services.framework_detector.detect.return_value = SimpleNamespace(
        framework="unknown", language="unknown",
        is_monorepo=False, project_name="test",
    )
    services.llm_service = MagicMock()
    services.llm_service.generate.return_value = MagicMock(
        content="OK", choices=[MagicMock(message=MagicMock(content="OK"))]
    )
    services.llm_service.chat.return_value = MagicMock(
        content="OK", choices=[MagicMock(message=MagicMock(content="OK"))]
    )
    services.embedding_service = MagicMock()
    services.embedding_service.embed.return_value = [0.1, 0.2]
    services.vector_memory = MagicMock()
    services.vector_memory.add_documents.return_value = None
    services.config = MagicMock()
    services.config.get_chat_config.return_value = {"model": "test"}
    services.config.get_agent_config.return_value = {"model": "test", "temperature": 0.7}
    services.config.get_retries_config.return_value = {"max_retries": 0}
    services.config.get_workflow_config.return_value = {"max_workflow_steps": 10}
    services.file_system = MagicMock()
    services.file_system.read_file.return_value = None
    services.execution_service = MagicMock()
    services.execution_service.create_empty_report.return_value = ExecutionReport()
    services.execution_service.execute.return_value = (
        ExecutionReport(), []
    )
    services.execution_service.execute.return_value = (
        ExecutionReport(), []
    )

    state = AgentState(workspace=workspace)
    state.execution_plan = MagicMock()
    state.metadata = {"needs_fix": False, "recovery_agent": None}
    return state, services


MOCK_PLAN = {
    "request_type": "create_project",
    "summary": "Create calculator",
    "requirements": ["Add"],
}


def fake_executor_llm(self, messages, **kwargs):
    return {
        "content": json.dumps({
            "analysis": "ok",
            "exit_code": 1,
            "summary": "Fail",
            "stdout": "",
            "stderr": "Error",
            "generated_files": [],
            "test_command": "test",
        }),
        "additional_kwargs": {},
        "tool_calls": [],
    }


def fake_reviewer_llm(self, messages, **kwargs):
    return {
        "content": json.dumps({
            "root_cause": "No failures detected",
            "affected_files": [],
            "fix_strategy": "No fix required",
            "confidence": 0.95,
        }),
        "additional_kwargs": {},
        "tool_calls": [],
    }


# Test
workspace = MagicMock()
workspace.path = "/tmp/test_ws"
workspace.name = "test"
workspace.get_files.return_value = []

state, services = make_state(workspace)
state.plan = MOCK_PLAN

planner = PlannerAgent(services)
state = planner.execute(state)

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

executor_task, executor_phase = None, None
for phase in state.execution_plan.phases:
    for task in phase.tasks:
        if task.agent == "Executor":
            executor_task, executor_phase = task, phase
            break
state.current_phase = executor_phase.phase
state.current_task_id = executor_task.id

executor = ExecutorAgent(services)
state = executor.execute(state)

print(f"After Executor: state.status = {state.status!r}")
print(f"After Executor: state.execution_report = {state.execution_report!r}")
print(f"After Executor: state.metadata = {state.metadata!r}")

review_json = json.dumps({
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.95,
})

with patch.object(MemoryAwareAgent, "invoke_llm", side_effect=fake_reviewer_llm):
    reviewer = ReviewerAgent(services)
    state = reviewer.execute(state)

print(f"\nAfter Reviewer: state.status = {state.status!r}")
print(f"After Reviewer: state.metadata = {state.metadata!r}")
print(f"After Reviewer: state.execution_report = {state.execution_report!r}")

router = WorkflowRouter()
next_agent = router.next_agent(state)
print(f"\nRouter next_agent = {next_agent!r}")

if next_agent is not None:
    print("FAIL: expected None, got", next_agent)
    # Check what the router sees
    recovery = (state.metadata or {}).get("recovery_agent")
    print(f"  recovery_agent = {recovery!r}")
    print(f"  status = {state.status!r}")
    sys.exit(1)
else:
    print("PASS")
    sys.exit(0)
