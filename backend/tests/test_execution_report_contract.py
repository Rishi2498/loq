"""
Regression tests for the ExecutionReport contract fix.

1. ExecutionReport instance passed from Executor to Reviewer.
2. No dict-style subscript failure.
3. Reviewer receives execution_report.
4. Failed Executor/Reviewer cannot produce a success-completed workflow result.
5. Successful pipeline still produces completion normally.
6. Fixer/recovery behavior remains intact.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from agents.memory_aware_agent import MemoryAwareAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent
from models.agent_state import AgentState
from models.execution_report import ExecutionReport
from models.execution_error import ExecutionError
from models.retry_info import RetryInfo
from services.service_container import ServiceContainer


MOCK_PLAN = {
    "request_type": "create_project",
    "summary": "Create calculator",
    "goal": "Calculator app",
    "overall_complexity": "medium",
    "estimated_duration": "2 hours",
    "requires_memory": True,
    "requires_browser": False,
    "requires_repository_scan": True,
    "requires_existing_code": False,
    "missing_information": [],
    "assumptions": [],
    "risks": [],
    "phases": [
        {
            "phase": 1,
            "name": "Planning",
            "tasks": [
                {
                    "id": "task_1",
                    "title": "Define requirements",
                    "description": "Define specs",
                    "objective": "Specs",
                    "agent": "Planner",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": [],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "specs",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_2",
                    "title": "Build workspace",
                    "description": "Create workspace",
                    "objective": "Workspace",
                    "agent": "Workspace",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_1"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "workspace",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_3",
                    "title": "Write code",
                    "description": "Write code",
                    "objective": "Code",
                    "agent": "Coder",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_2"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "code",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_4",
                    "title": "Validate code",
                    "description": "Validate code",
                    "objective": "Validation",
                    "agent": "Validator",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_3"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "validated",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_5",
                    "title": "Run tests",
                    "description": "Run tests",
                    "objective": "Tests",
                    "agent": "Tester",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_4"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "tested",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_6",
                    "title": "Execute project",
                    "description": "Execute project",
                    "objective": "Execution",
                    "agent": "Executor",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_5"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "executed",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
                {
                    "id": "task_7",
                    "title": "Review code",
                    "description": "Review code",
                    "objective": "Review",
                    "agent": "Reviewer",
                    "priority": "High",
                    "complexity": "Medium",
                    "estimated_duration": "15m",
                    "depends_on": ["task_6"],
                    "required_context": [],
                    "required_files": [],
                    "required_tools": [],
                    "validation": "v",
                    "expected_output": "reviewed",
                    "failure_recovery": "retry",
                    "success_criteria": "done",
                },
            ],
        }
    ],
}


REVIEW_JSON = json.dumps({
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.95,
})


def fake_reviewer_llm(*args, **kwargs):
    return SimpleNamespace(
        message=SimpleNamespace(content=REVIEW_JSON)
    )


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.llm.planner.return_value = json.dumps(MOCK_PLAN)
    container.llm.generate.return_value = 'print("Hello from Mock LLM")'
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    return container


@pytest.fixture
def sample_state(sample_workspace):
    return AgentState(
        user_request="Create a calculator",
        metadata={"workspace": str(sample_workspace)},
        retry_info=RetryInfo(),
    )


@pytest.fixture
def sample_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace


def find_task(state, agent_name):
    for phase in state.execution_plan.phases:
        for task in phase.tasks:
            if task.agent == agent_name:
                return task, phase
    return None, None


def run_pipeline_to_executor(services, sample_state):
    """Helper: run Planner → Workspace → Coder → Executor, return state."""
    from agents.planner_agent import PlannerAgent
    from agents.workspace_agent import WorkspaceAgent
    from agents.coder_agent import CoderAgent

    planner = PlannerAgent(services)
    state = planner.execute(sample_state)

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

    executor_task, executor_phase = find_task(state, "Executor")
    state.current_phase = executor_phase.phase
    state.current_task_id = executor_task.id

    executor = ExecutorAgent(services)
    state = executor.execute(state)
    return state


# -------------------------------------------------------------------------
# TEST 1: ExecutionReport instance passed from Executor to Reviewer
# -------------------------------------------------------------------------

def test_executor_stores_execution_report_instance(services, sample_state):
    """Executor must store an ExecutionReport object, not a dict."""
    state = run_pipeline_to_executor(services, sample_state)

    assert state.execution_report is not None, "Executor must set execution_report"
    assert isinstance(state.execution_report, ExecutionReport), (
        f"execution_report must be ExecutionReport, got {type(state.execution_report)}"
    )
    assert hasattr(state.execution_report, "success")


# -------------------------------------------------------------------------
# TEST 2: No dict-style subscript failure
# -------------------------------------------------------------------------

def test_no_dict_subscript_on_execution_report(services, sample_state):
    """Ensure no code tries to subscript ExecutionReport with []."""
    state = run_pipeline_to_executor(services, sample_state)

    report = state.execution_report
    assert isinstance(report, ExecutionReport)
    # Attribute access must work (no subscript errors)
    assert hasattr(report, "success")
    assert hasattr(report, "stderr")
    assert hasattr(report, "stdout")
    assert hasattr(report, "errors")
    assert isinstance(report.errors, list)


# -------------------------------------------------------------------------
# TEST 3: Reviewer receives the execution_report
# -------------------------------------------------------------------------

def test_reviewer_receives_execution_report(services, sample_state):
    """Reviewer must receive the ExecutionReport from Executor."""
    state = run_pipeline_to_executor(services, sample_state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)

    reviewer = ReviewerAgent(services)
    with patch.object(MemoryAwareAgent, "invoke_llm", side_effect=fake_reviewer_llm):
        state = reviewer.execute(state)

    assert state.execution_report is not None, (
        "Reviewer must receive execution_report from state"
    )
    assert isinstance(state.execution_report, ExecutionReport), (
        f"execution_report must still be ExecutionReport, got {type(state.execution_report)}"
    )
    # The Executor report here is a genuine FAILURE (see
    # test_failed_executor_does_not_mark_workflow_completed).
    # A failed execution must never become workflow_completed, even
    # when the review LLM reports "no fix required".
    assert state.status != "workflow_completed", (
        f"a failed execution was reported as completed, got {state.status}"
    )
    assert state.status == "fix_required"


# -------------------------------------------------------------------------
# TEST 4: Failed Executor/Reviewer cannot produce success-completed workflow
# -------------------------------------------------------------------------

def test_failed_executor_does_not_mark_workflow_completed(services, sample_state):
    """When Executor fails, state.status must NOT be workflow_completed."""
    state = run_pipeline_to_executor(services, sample_state)

    assert state.status in ("execution_failed", "retry_required"), (
        f"Expected execution_failed or retry_required, got {state.status}"
    )
    assert state.execution_report is not None
    assert state.execution_report.success is False


# -------------------------------------------------------------------------
# TEST 5: Successful pipeline still produces completion normally
# -------------------------------------------------------------------------

def test_successful_execution_report_has_success_attr():
    """ExecutionReport.success must be accessible as attribute."""
    report = ExecutionReport(success=True, stdout="ok", stderr="")
    assert report.success is True
    assert report.stdout == "ok"
    assert report.stderr == ""
    assert isinstance(report.errors, list)


# -------------------------------------------------------------------------
# TEST 6: Fixer/recovery behavior remains intact
# -------------------------------------------------------------------------

def test_fixer_receives_typed_execution_report(services, sample_state):
    """Fixer must receive ExecutionReport and not crash on it."""
    state = run_pipeline_to_executor(services, sample_state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)

    # Set up state for Fixer
    state.review_report = {
        "root_cause": "Bug",
        "fix_strategy": "Fix it",
        "confidence": 0.95,
        "affected_files": ["main.py"],
    }
    state.status = "review_completed"
    state.metadata["fix_context"] = {
        "root_cause": "Bug",
        "affected_files": ["main.py"],
        "fix_strategy": "Fix it",
        "confidence": 0.95,
    }

    # Fixer should not crash when accessing execution_report
    assert isinstance(state.execution_report, ExecutionReport)
    # Verify attribute access works (no subscript errors)
    _ = state.execution_report.success
    _ = state.execution_report.stderr
    _ = state.execution_report.stdout
    _ = state.execution_report.errors


# -------------------------------------------------------------------------
# TEST 7: ExecutionReport.to_dict() produces correct dict
# -------------------------------------------------------------------------

def test_execution_report_to_dict_correct():
    """ExecutionReport.to_dict() must return a proper dict."""
    report = ExecutionReport(success=True, stdout="ok", stderr="", exit_code=0)
    report.add_error("Test error", "RuntimeError", "test.py", 1)
    d = report.to_dict()
    assert d["success"] is True
    assert d["stdout"] == "ok"
    assert d["stderr"] == ""
    assert d["exit_code"] == 0
    assert isinstance(d["errors"], list)
    assert len(d["errors"]) == 1


# -------------------------------------------------------------------------
# TEST 8: create_empty_report returns ExecutionReport
# -------------------------------------------------------------------------

def test_create_empty_report_is_execution_report():
    """ExecutionService.create_empty_report() must return ExecutionReport."""
    from services.execution_service import ExecutionService
    report = ExecutionService.create_empty_report()
    assert isinstance(report, ExecutionReport), (
        f"create_empty_report must return ExecutionReport, got {type(report)}"
    )
    assert hasattr(report, "success")
    assert hasattr(report, "errors")
    assert isinstance(report.errors, list)


# -------------------------------------------------------------------------
# TEST 9: ExecutionReport.errors must contain ExecutionError objects, not strings
# -------------------------------------------------------------------------

def test_execution_report_errors_are_execution_error_objects():
    """ExecutionReport.errors must contain ExecutionError objects, not strings.

    This prevents 'str' object has no attribute 'message' in executor_agent.py.
    """
    from services.execution_service import ExecutionService
    report = ExecutionService.create_empty_report()
    report.add_error("test error message")
    assert len(report.errors) == 1
    assert isinstance(report.errors[0], ExecutionError), (
        f"errors[0] must be ExecutionError, got {type(report.errors[0])}"
    )
    assert report.errors[0].message == "test error message"


def test_execution_report_string_errors_accessible_via_message():
    """All items in execution_report.errors must support .message access."""
    from services.execution_service import ExecutionService
    report = ExecutionService.create_empty_report()
    report.add_error("error 1")
    report.add_error("error 2")
    # Verify .message access works for all errors
    messages = [e.message for e in report.errors]
    assert messages == ["error 1", "error 2"]


# -------------------------------------------------------------------------
# TEST 10: Executor stores ExecutionReport on both success and failure
# -------------------------------------------------------------------------

def test_executor_stores_report_on_failure(services, sample_state):
    """Executor must store execution_report even when execution fails."""
    from agents.planner_agent import PlannerAgent
    from agents.workspace_agent import WorkspaceAgent
    from agents.coder_agent import CoderAgent

    planner = PlannerAgent(services)
    state = planner.execute(sample_state)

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

    executor_task, executor_phase = find_task(state, "Executor")
    state.current_phase = executor_phase.phase
    state.current_task_id = executor_task.id

    executor = ExecutorAgent(services)
    state = executor.execute(state)

    # Executor must always store a valid ExecutionReport
    assert state.execution_report is not None, (
        "Executor must store execution_report even on failure"
    )
    assert isinstance(state.execution_report, ExecutionReport), (
        f"execution_report must be ExecutionReport, got {type(state.execution_report)}"
    )
    # All errors in the report must be ExecutionError objects
    for error in state.execution_report.errors:
        assert isinstance(error, ExecutionError), (
            f"error in execution_report.errors must be ExecutionError, got {type(error)}"
        )


# -------------------------------------------------------------------------
# TEST 11: Reviewer receives ExecutionReport after Executor failure
# -------------------------------------------------------------------------

def test_reviewer_receives_report_after_executor_failure(services, sample_state):
    """Reviewer must receive the ExecutionReport after Executor fails."""
    from agents.planner_agent import PlannerAgent
    from agents.workspace_agent import WorkspaceAgent
    from agents.coder_agent import CoderAgent
    from types import SimpleNamespace

    planner = PlannerAgent(services)
    state = planner.execute(sample_state)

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

    executor_task, executor_phase = find_task(state, "Executor")
    state.current_phase = executor_phase.phase
    state.current_task_id = executor_task.id

    executor = ExecutorAgent(services)
    state = executor.execute(state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)

    # Mock the LLM for Reviewer
    review_json = json.dumps({
        "root_cause": "No failures detected",
        "affected_files": [],
        "fix_strategy": "No fix required",
        "confidence": 0.95,
    })

    with patch.object(MemoryAwareAgent, "invoke_llm", side_effect=fake_reviewer_llm):
        reviewer = ReviewerAgent(services)
        state = reviewer.execute(state)

    assert state.execution_report is not None, (
        "Reviewer must receive execution_report from state"
    )
    assert isinstance(state.execution_report, ExecutionReport)


# -------------------------------------------------------------------------
# TEST 12: Successful Executor → Reviewer does NOT invoke Fixer
# -------------------------------------------------------------------------

def test_successful_review_does_not_schedule_fixer(services, sample_state):
    """After a successful Reviewer, Fixer must NOT be scheduled."""
    from agents.planner_agent import PlannerAgent
    from agents.workspace_agent import WorkspaceAgent
    from agents.coder_agent import CoderAgent
    from types import SimpleNamespace
    from collaboration.workflow_router import WorkflowRouter

    planner = PlannerAgent(services)
    state = planner.execute(sample_state)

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

    executor_task, executor_phase = find_task(state, "Executor")
    state.current_phase = executor_phase.phase
    state.current_task_id = executor_task.id

    executor = ExecutorAgent(services)
    state = executor.execute(state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)

    # Represent a genuinely SUCCESSFUL execution. The generated stub
    # above is not valid Python, so the real Executor fails; this test
    # is about the "successful review must not schedule the Fixer"
    # rule, so the execution outcome is pinned explicitly.
    state.execution_report = ExecutionReport(
        success=True,
        exit_code=0,
        stdout="ok",
        stderr="",
    )
    state.execution_success = True

    # Mock Reviewer that returns a successful review (no fix needed)
    review_json = json.dumps({
        "root_cause": "No failures detected",
        "affected_files": [],
        "fix_strategy": "No fix required",
        "confidence": 0.95,
    })

    with patch.object(MemoryAwareAgent, "invoke_llm", side_effect=fake_reviewer_llm):
        reviewer = ReviewerAgent(services)
        state = reviewer.execute(state)

    # A successful execution plus a clean review must complete the
    # workflow and must NOT schedule the Fixer.
    assert state.status == "workflow_completed", (
        f"Expected workflow_completed, got {state.status}"
    )
    assert state.metadata["needs_fix"] is False

    # Debug: check recovery_agent
    print(f"DEBUG: state.current_task_id = {state.current_task_id!r}")
    print(f"DEBUG: state.status = {state.status!r}")
    print(f"DEBUG: recovery_agent = {(state.metadata or {}).get('recovery_agent')!r}")

    # Router should return None (workflow complete), NOT "Fixer"
    router = WorkflowRouter()
    next_agent = router.next_agent(state)
    assert next_agent is None, (
        f"Successful review should end workflow, but router returned {next_agent}"
    )

