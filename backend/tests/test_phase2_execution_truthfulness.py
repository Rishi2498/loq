"""
Phase 2 regression tests: the Executor -> ExecutionReport -> Reviewer
-> workflow status -> Project Card path must never report success for
a failed execution.

Contract under test:
    1. `ExecutionReport.success` is the ONLY success signal.
       A contradictory `exit_code == 0` on a failed report must not
       promote the report to success anywhere in the pipeline.
    2. A failed report may never yield `status == "workflow_completed"`
       or a truthy success flag on the API result.
    3. The Fixer may never claim a verified fix when no report exists.
    4. A raising Fixer must not crash the controller with
       UnboundLocalError.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from agents.memory_aware_agent import MemoryAwareAgent
from api.routes import _build_project_result
from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.state_manager import StateManager
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_report import ExecutionReport


# -------------------------------------------------------------------------
# helpers
# -------------------------------------------------------------------------

def _reviewer_llm(review: dict):
    payload = json.dumps(review)

    def fake(*args, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=payload)
        )

    return fake


NO_FIX_REVIEW = {
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.9,
}


def _state_with_report(report: ExecutionReport) -> AgentState:
    state = AgentState()
    state.user_request = "Build it."
    state.status = "execution_failed"
    state.execution_report = report
    state.execution_success = report.success
    state.metadata = {}
    return state


def _run_reviewer(state: AgentState) -> AgentState:
    services = MagicMock()
    services.vector_memory.search_text.return_value = ""

    from agents.reviewer_agent import ReviewerAgent

    reviewer = ReviewerAgent(services)

    with patch.object(
        MemoryAwareAgent,
        "invoke_llm",
        side_effect=_reviewer_llm(NO_FIX_REVIEW),
    ):
        return reviewer.execute(state)


# -------------------------------------------------------------------------
# 1. failed report must never complete the workflow
# -------------------------------------------------------------------------

def test_reviewer_failed_report_never_completes_workflow():
    """Reviewer must not mark a failed execution as completed."""

    state = _state_with_report(
        ExecutionReport(success=False, exit_code=1, stderr="boom")
    )

    result = _run_reviewer(state)

    assert result.status != "workflow_completed", (
        "a failed execution was reported as a completed workflow"
    )
    assert result.status == "fix_required"
    assert result.metadata["needs_fix"] is True
    assert result.execution_success is False


def test_reviewer_contradictory_exit_code_zero_is_not_success():
    """`exit_code == 0` must not override `success=False`."""

    state = _state_with_report(
        ExecutionReport(success=False, exit_code=0)
    )

    result = _run_reviewer(state)

    assert result.status != "workflow_completed"
    assert result.status == "fix_required"
    assert result.execution_success is False


def test_reviewer_successful_report_still_completes():
    """The healthy path must keep completing the workflow."""

    state = _state_with_report(
        ExecutionReport(success=True, exit_code=0)
    )

    result = _run_reviewer(state)

    assert result.status == "workflow_completed"
    assert result.metadata["needs_fix"] is False
    assert result.execution_success is True


# -------------------------------------------------------------------------
# 2. Project Card must not report a failed run as passing
# -------------------------------------------------------------------------

def test_project_result_failed_report_is_failure():
    state = _state_with_report(
        ExecutionReport(success=False, exit_code=0)
    )

    result = _build_project_result(state)

    assert result["tests_passed"] is False, (
        "Project Card reported tests as passed for a failed report"
    )
    assert result["build_success"] is False


def test_project_result_successful_report_is_success():
    """
    A successful build is NOT evidence that tests passed.

    The real E2E produced a green Project Card from a successful
    execution report while no test suite existed at all. Build success
    and test success are independent facts.
    """
    state = _state_with_report(
        ExecutionReport(success=True, exit_code=0)
    )

    result = _build_project_result(state)

    assert result["build_success"] is True
    assert result["tests_passed"] is False, (
        "a passing build was reported as passing tests"
    )
    assert result["tests_available"] is False


def test_project_result_reports_tester_results_when_present():
    state = _state_with_report(
        ExecutionReport(success=True, exit_code=0)
    )
    state.test_report = {
        "passed": True,
        "tests_available": True,
        "tests_run": 4,
    }

    result = _build_project_result(state)

    assert result["tests_passed"] is True
    assert result["tests_available"] is True
    assert result["tests_run"] == 4
    assert result["build_success"] is True


def test_project_result_never_infers_tests_from_execution():
    """
    A failed build with no test report must not claim passing tests.
    """
    state = _state_with_report(
        ExecutionReport(success=False, exit_code=1)
    )
    state.test_report = {
        "passed": False,
        "tests_available": True,
        "tests_run": 3,
    }

    result = _build_project_result(state)

    assert result["tests_passed"] is False
    assert result["build_success"] is False
    assert result["build_exit_code"] == 1


def test_project_result_without_report_is_not_success():
    state = AgentState()
    state.status = "workflow_completed"

    result = _build_project_result(state)

    assert result["tests_passed"] is False
    assert result["build_success"] is False


# -------------------------------------------------------------------------
# 3. Fixer must not claim a verified fix without a report
# -------------------------------------------------------------------------

def test_fixer_without_report_does_not_claim_success():
    from agents.fix_agent import FixerAgent

    state = AgentState()
    state.user_request = "Build it."
    state.status = "fix_required"
    state.execution_report = None
    state.execution_success = False
    state.metadata = {}
    state.review_report = {"fix_strategy": "No fix required"}

    services = MagicMock()
    services.vector_memory.search_text.return_value = ""

    fixer = FixerAgent(services)
    result = fixer.execute(state)

    assert result.execution_success is False
    assert result.status != "workflow_completed"
    assert result.metadata["fixer_mode"] == "transition_unverified"

    assert any(
        "could not be verified" in err
        for err in result.errors
    ), f"missing verification error in {result.errors}"

    unverified = [
        r for r in result.reflections if r.get("success") is True
    ]
    assert unverified == [], (
        f"Fixer claimed a successful reflection: {unverified}"
    )


# -------------------------------------------------------------------------
# 4. controller must survive a raising Fixer
# -------------------------------------------------------------------------

class _RaisingFixer:
    name = "Fixer"

    def execute(self, state):
        raise RuntimeError("fixer exploded")


def _controller_with(agent):
    pipeline = AgentPipeline.__new__(AgentPipeline)
    pipeline._agents = {}
    pipeline._order = []
    pipeline.services = None
    pipeline.register(agent)

    return ExecutionController(
        pipeline=pipeline,
        router=WorkflowRouter(),
        state_manager=StateManager(),
    )


def test_controller_fixer_exception_does_not_raise_unbound():
    """A raising Fixer must not trigger UnboundLocalError."""

    controller = _controller_with(_RaisingFixer())

    state = AgentState()
    state.user_request = "Build it."
    state.status = "fix_required"
    state.metadata = {}
    state.execution_plan = None
    state.fix_attempts = 0

    try:
        final = controller.execute(state)
    except UnboundLocalError as exc:  # pragma: no cover
        pytest.fail(f"UnboundLocalError in controller: {exc}")

    assert final is not None
    assert final.status != "workflow_completed"
