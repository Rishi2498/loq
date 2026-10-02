"""
Regression tests for the Executor root-cause fix.

Root cause (reproduced chain):
    npm install fails fast -> ExecutionService returns early with
    report.stderr == "" -> ExecutorAgent.remember_runtime_error("") ->
    VectorMemory.add("") -> SentenceTransformerProvider.embed("") == []
    -> chroma collection.add(embeddings=[[]]) ->
    normalize_embeddings -> target[0][0] ->
    IndexError: list index out of range in add.

Contract fixes covered here:
    1. VectorMemory.add() never feeds empty text to Chroma.
    2. ExecutionService failure paths populate stdout/stderr and the
       report always exposes test_* attribute fields.
    3. ExecutorAgent never raises on an internal exception: it records
       a structured failed ExecutionReport on AgentState.
    4. ReviewerAgent never raises "Execution report not found": it
       builds a structured review context from the failed execution.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from agents.executor_agent import ExecutorAgent
from agents.memory_aware_agent import MemoryAwareAgent
from agents.reviewer_agent import ReviewerAgent
from models.agent_state import AgentState
from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from models.retry_info import RetryInfo
from services.execution_service import ExecutionService
from services.vector_memory import VectorMemory


# -------------------------------------------------------------------------
# 1. Empty text must never reach Chroma (root cause of the IndexError)
# -------------------------------------------------------------------------

def test_vector_memory_add_empty_text_is_noop():
    """VectorMemory.add() must ignore empty strings (no chroma call)."""

    vm = VectorMemory.__new__(VectorMemory)
    vm.embedding_provider = None
    vm.collection = None

    assert vm.add("") == ""
    assert vm.add("   \n\t ") == ""


# -------------------------------------------------------------------------
# 2. ExecutionService failure path populates report fields
# -------------------------------------------------------------------------

@patch("services.execution_service.FrameworkRunner")
def test_execution_service_populates_failure_fields(mock_framework):
    """A failed npm build must still produce stdout/stderr/test_*."""

    failed_build = ExecutionReport(
        success=False,
        exit_code=1,
        stdout="build stdout",
        stderr="build stderr",
        command="npm run build",
    )

    mock_framework.install.return_value = [
        ExecutionReport(success=True, exit_code=0)
    ]
    mock_framework.build.return_value = [failed_build]

    project = ProjectInfo(
        framework="vite",
        root=".",
    )

    report = ExecutionService.execute(project)

    assert report.success is False
    assert report.stderr == "build stderr"
    assert report.stdout == "build stdout"
    assert report.metadata["failed_command"] == "npm run build"
    assert report.exit_code == 1
    # Report contract: test fields always present
    assert report.test_stdout == ""
    assert report.test_stderr == ""
    assert report.test_exit_code == -1


def test_execution_report_exposes_test_fields_by_default():
    """Every ExecutionReport carries test_* attributes (no AttributeError)."""

    report = ExecutionReport(success=False, stderr="boom")

    assert report.test_stdout == ""
    assert report.test_stderr == ""
    assert report.test_exit_code == -1


# -------------------------------------------------------------------------
# 3. Executor never raises on an internal exception
# -------------------------------------------------------------------------

@patch("agents.executor_agent.FrameworkDetector")
@patch("agents.executor_agent.ExecutionService.execute")
def test_executor_never_raises_on_internal_error(
    mock_execute,
    mock_detector,
    sample_state,
):
    """An internal Executor exception must yield a structured failed report."""

    mock_detector.detect.return_value = ProjectInfo(
        framework="vite",
        root=str(sample_state.metadata["workspace"]),
    )
    mock_execute.side_effect = RuntimeError("boom")

    services = MagicMock()
    services.vector_memory.search_text.return_value = ""
    agent = ExecutorAgent(services)
    agent.get_repository_context = MagicMock(return_value="context")

    state = agent.execute(sample_state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)
    assert state.execution_report.success is False
    assert state.execution_success is False
    assert state.status == "execution_failed"
    assert "boom" in state.errors


# -------------------------------------------------------------------------
# 4. Reviewer never raises "Execution report not found"
# -------------------------------------------------------------------------

def test_reviewer_no_raise_when_report_missing(sample_state):
    """Reviewer must produce a structured review instead of raising."""

    review_json = json.dumps({
        "root_cause": "No failures detected",
        "affected_files": [],
        "fix_strategy": "No fix required",
        "confidence": 0.95,
    })

    def fake_reviewer_llm(*args, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=review_json)
        )

    services = MagicMock()
    services.vector_memory.search_text.return_value = ""

    reviewer = ReviewerAgent(services)

    with patch.object(
        MemoryAwareAgent,
        "invoke_llm",
        side_effect=fake_reviewer_llm,
    ):
        state = reviewer.execute(sample_state)

    assert state.execution_report is not None
    assert isinstance(state.execution_report, ExecutionReport)
    assert state.execution_report.success is False
    assert isinstance(state.review_report, dict)