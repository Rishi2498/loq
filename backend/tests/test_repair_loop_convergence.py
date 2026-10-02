"""Regressions for the five-attempt repair loop of run 20261002_220059.

The historical run (``workspace/20261002_220059``) sent a FastAPI
project through five identical repairs and then stopped on an
unreviewed state. The chain that produced it:

1. The Tester found no test files, so no test ever ran, and set
   ``needs_tests``.
2. The Executor ran the declared ``pytest`` command, which was not
   installed, and recorded
   ``[WinError 2] The system cannot find the file specified``.
3. The Reviewer decided whether tests had failed by searching runner
   output for the substring ``"error"``. ``WinError`` contains
   ``error``, so a missing test runner was read as a failed test
   suite. Because execution had succeeded, neither of the reviewer's
   two branches decided the outcome, and the speculative
   ``fix_strategy`` from the root-cause prompt survived.
4. That strategy invented a missing ``package.json`` for a Python
   project. The Fixer rewrote ``main.py`` with byte-identical content
   five times; nothing detected the lack of progress.
5. Nothing re-ran validation or tests after a repair, so the card
   reported a passing validation of files that no longer existed, and
   the loop ended with the final repair never reviewed.

Contracts pinned here:
    A. A repair loop is driven by structured evidence, never by
       substrings in runner output.
    B. A repair that cannot progress stops with a truthful reason.
    C. Validation, tests and review describe the files as they are
       after the last modification.
    D. The Project Card never claims work that did not happen.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.reviewer_agent import ReviewerAgent
from api.routes import _build_project_result
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from services.test_runner import _runner_missing
from services.validator_service import ValidatorService

from tests.test_final_review_truthfulness import (
    FakeAgent,
    drained_plan,
    make_controller,
)


# The exact `fix_strategy` the model returned on all five attempts.
HALLUCINATED_REVIEW = {
    "root_cause": "Missing package.json file causing script execution failure",
    "affected_files": ["main.py"],
    "fix_strategy": 'Create package.json with "start": "uvicorn main:app" script',
    "confidence": 0.95,
}

CLEAN_REVIEW = {
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.95,
}


def _run_reviewer(state, review):
    services = MagicMock()
    services.vector_memory.search_text.return_value = ""
    payload = json.dumps(review)

    def fake(*args, **kwargs):
        return SimpleNamespace(message=SimpleNamespace(content=payload))

    with patch.object(
        MemoryAwareAgent,
        "invoke_llm",
        side_effect=fake,
    ):
        return ReviewerAgent(services).execute(state)


def _historical_state(**metadata):
    """
    The failed run's state: a FastAPI project that ran fine, with a
    missing test runner recorded as test stderr.
    """

    state = AgentState(user_request="can u build projects like claude and antigravity")
    state.metadata = dict(metadata)
    state.metadata.setdefault("step_sequence", 21)
    state.generated_files = ["main.py", "requirements.txt"]
    state.workspace = "workspace/20261002_220059"
    state.project_info = ProjectInfo(
        framework="fastapi",
        root=state.workspace,
        run_command=["uvicorn", "main:app", "--reload"],
        build_command=[],
    )

    # Execution succeeded.
    state.execution_report = ExecutionReport(
        success=True,
        exit_code=0,
        command="uvicorn main:app --reload",
        project_type="fastapi",
        metadata={
            "commands_attempted": "run",
            "run": {
                "command": "uvicorn main:app --reload",
                "executed": True,
            },
        },
    )
    state.execution_success = True

    # The Tester found no tests at all.
    state.test_report = {
        "passed": False,
        "tests_run": 0,
        "tests_available": False,
        "needs_tests": True,
        "test_files": [],
        "reason": (
            "No automated test suite in this project (no test files "
            "and no package.json 'test' script). Tests did not run."
        ),
    }

    # The Executor could not start the declared pytest command.
    state.execution_report.test_exit_code = -1
    state.execution_report.test_stderr = (
        "[WinError 2] The system cannot find the file specified"
    )
    state.test_stderr = state.execution_report.test_stderr

    state.validation_report = {"passed": True}

    # The reviewer did run, and it asked for a repair.
    state.review_report = dict(HALLUCINATED_REVIEW)

    return state


# =========================================================================
# A. structured evidence, not substrings
# =========================================================================


def test_missing_test_runner_does_not_start_a_repair_loop():
    """
    The historical defect: `[WinError 2]` contains the substring
    "error", so a missing pytest binary was read as a failed test
    suite and the project entered a repair loop that never converged.
    """

    state = _historical_state()

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    assert result.metadata["needs_fix"] is False
    assert result.metadata["review_decision"] == "clean"
    assert result.status == "workflow_completed"


def test_no_test_run_is_not_a_test_failure():
    state = _historical_state()

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    evidence = result.metadata["test_evidence"]

    assert evidence["tests_run"] == 0
    assert evidence["tests_failed"] is False
    assert evidence["runner_unavailable"] is True


def test_word_error_in_test_output_is_not_a_failure():
    """A passing run whose output merely mentions a word is clean."""

    state = _historical_state()
    state.test_report = {
        "passed": True,
        "tests_run": 4,
        "tests_available": True,
        "needs_tests": False,
    }
    state.test_stdout = "3 passed, 0 errors"
    state.test_stderr = ""

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    assert result.metadata["needs_fix"] is False


def test_genuine_test_failure_still_requires_a_repair():
    """The fix must not weaken a real failure."""

    state = _historical_state()
    state.test_report = {
        "passed": False,
        "tests_run": 3,
        "tests_available": True,
        "needs_tests": False,
    }
    state.test_stdout = "FAILED tests/test_api.py::test_create"
    state.test_stderr = ""

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    assert result.metadata["needs_fix"] is True
    assert result.status == "fix_required"
    assert result.metadata["test_evidence"]["tests_failed"] is True


def test_failed_execution_still_requires_a_repair():
    state = _historical_state()
    state.execution_report.success = False
    state.execution_report.exit_code = 1

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    assert result.metadata["needs_fix"] is True
    assert result.status == "fix_required"


def test_zero_tests_collected_is_not_a_failure():
    """pytest running but collecting nothing is not a broken test."""

    state = _historical_state()
    state.test_report = {
        "passed": False,
        "tests_run": 0,
        "tests_available": True,
        "needs_tests": False,
    }
    state.test_stdout = "no tests ran"
    state.test_stderr = ""

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    assert result.metadata["needs_fix"] is False


def test_missing_tests_are_reported_as_a_completeness_gap():
    """
    A project with no tests is incomplete, not broken. It is reported
    truthfully instead of being handed to the model as a defect.
    """

    state = _historical_state()

    result = _run_reviewer(state, HALLUCINATED_REVIEW)

    gaps = result.metadata["completeness_gaps"]

    assert gaps, "a project with no tests must report a gap"
    assert "test" in gaps[0].lower()

    card = _build_project_result(result)

    assert card["completeness_gaps"] == gaps
    assert card["tests_status"] == "not_available"


# =========================================================================
# B. a loop that cannot progress stops, and says why
# =========================================================================


def _no_progress_controller(fixer_metadata):
    calls: list[str] = []

    def executor(state):
        calls.append("Executor")
        state.execution_report = ExecutionReport(
            success=False, exit_code=1, stderr="boom"
        )
        state.execution_success = False
        state.status = "retry_required"
        return state

    def reviewer(state):
        calls.append("Reviewer")
        state.status = "fix_required"
        state.metadata["needs_fix"] = True
        state.metadata["review_required"] = False
        return state

    def fixer(state):
        calls.append("Fixer")
        state.fix_attempts += 1
        state.status = "fixing_completed"
        state.metadata["review_required"] = True
        state.metadata.update(fixer_metadata)
        return state

    # The post-repair chain re-runs validation and tests, so the
    # pipeline has to contain them.
    def validator(state):
        calls.append("Validator")
        state.validation_report = {"passed": True}
        state.status = "validation_completed"
        state.metadata["validation_stale"] = False
        return state

    def tester(state):
        calls.append("Tester")
        state.status = "testing_completed"
        state.metadata["tests_stale"] = False
        return state

    controller = make_controller(
        [
            FakeAgent("Executor", executor),
            FakeAgent("Validator", validator),
            FakeAgent("Tester", tester),
            FakeAgent("Reviewer", reviewer),
            FakeAgent("Fixer", fixer),
        ],
        max_fix_loops=5,
    )

    state = AgentState(user_request="Build it.")
    state.status = "execution_failed"
    state.metadata = {"workspace": "workspace/proj"}
    state.workspace = "workspace/proj"
    state.execution_plan = drained_plan()

    return controller.execute(state), calls


def test_repair_that_changes_nothing_stops_the_loop(tmp_path):
    """
    The historical loop: five repairs, five byte-identical files, then
    an unreviewed stop. It must stop on the first no-progress repair.
    """

    result, calls = _no_progress_controller(
        {"repair_changed": False}
    )

    assert calls.count("Fixer") == 1, (
        f"a repair that changes nothing must not be retried: {calls}"
    )
    assert result.metadata["fix_loop_exhausted"] is True
    assert "no change" in result.metadata["fix_loop_stop_reason"]


def test_repeated_identical_repair_stops_the_loop():
    """Two identical repairs are proof the loop cannot converge."""

    result, calls = _no_progress_controller(
        {"repair_changed": True, "repair_repeated": True}
    )

    assert calls.count("Fixer") == 1
    assert result.metadata["fix_loop_exhausted"] is True
    assert (
        "identical to the previous attempt"
        in result.metadata["fix_loop_stop_reason"]
    )


def test_progressing_repair_is_not_cut_short():
    """The guard must not fire on a repair that is making progress."""

    result, calls = _no_progress_controller(
        {"repair_changed": True, "repair_repeated": False}
    )

    # It still runs to the attempt budget.
    assert calls.count("Fixer") == 5
    assert result.metadata["fix_loop_stop_reason"] == (
        "Maximum fix attempts reached."
    )


def test_agents_without_progress_accounting_are_unaffected():
    """Metadata written before the guard existed must still work."""

    result, calls = _no_progress_controller({})

    assert calls.count("Fixer") == 5


def test_no_progress_is_never_reported_as_a_success():
    result, _ = _no_progress_controller({"repair_changed": False})

    card = _build_project_result(result)

    assert card["success"] is False
    assert card["fix_loop_stop_reason"]


# =========================================================================
# C. evidence describes the files as they are now
# =========================================================================


def test_router_revalidates_after_a_repair():
    """
    Validation that ran before a repair describes files that no
    longer exist, so it is re-run.
    """

    state = AgentState(user_request="Build it.")
    state.status = "fixing_completed"
    state.metadata = {"repair_changed": True}
    state.execution_plan = drained_plan()

    assert WorkflowRouter().next_agent(state) == "Validator"


def test_router_runs_tests_after_post_repair_validation():
    state = AgentState(user_request="Build it.")
    state.status = "validation_completed"
    state.metadata = {"repair_changed": True}
    state.execution_plan = drained_plan()

    assert WorkflowRouter().next_agent(state) == "Tester"


def test_router_executes_after_post_repair_testing():
    state = AgentState(user_request="Build it.")
    state.status = "testing_completed"
    state.metadata = {"repair_changed": True}
    state.execution_plan = drained_plan()

    assert WorkflowRouter().next_agent(state) == "Executor"


def test_router_reviews_a_project_that_fails_post_repair_validation():
    state = AgentState(user_request="Build it.")
    state.status = "validation_failed"
    state.metadata = {"repair_changed": True}
    state.execution_plan = drained_plan()

    assert WorkflowRouter().next_agent(state) == "Reviewer"


def test_initial_pipeline_is_unaffected_by_the_repair_chain():
    """No repair recorded means the DAG still drives the run."""

    state = AgentState(user_request="Build it.")
    state.status = "fixing_completed"
    state.metadata = {}
    state.execution_plan = drained_plan()

    assert WorkflowRouter().next_agent(state) == "Executor"


def test_stale_validation_is_never_reported_as_a_passing_validation():
    """
    The historical card claimed `validation_passed: true` after five
    repairs, none of which had been re-validated.
    """

    state = _historical_state()
    state.metadata["validation_stale"] = True
    state.metadata["review_decision"] = "clean"
    state.metadata["review_sequence"] = 21
    state.metadata["step_sequence"] = 21

    card = _build_project_result(state)

    assert card["validation_passed"] is False
    assert card["validation_stale"] is True
    assert card["success"] is False


def test_revalidation_clears_staleness(tmp_path):
    from services.service_container import ServiceContainer
    from agents.validator_agent import ValidatorAgent

    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI\n", encoding="utf-8"
    )

    state = AgentState(user_request="Build it.")
    state.metadata = {
        "workspace": str(tmp_path),
        "validation_stale": True,
    }
    state.generated_files = ["main.py"]

    ValidatorAgent(ServiceContainer()).execute(state)

    assert state.metadata["validation_stale"] is False
    assert state.validation_report["passed"] is True


def test_tester_run_clears_test_staleness():
    from services.service_container import ServiceContainer
    from agents.tester_agent import TesterAgent

    state = AgentState(user_request="Build it.")
    state.metadata = {"workspace": "workspace/proj", "tests_stale": True}
    state.generated_files = ["main.py"]

    TesterAgent(ServiceContainer()).execute(state)

    assert state.metadata["tests_stale"] is False


def test_stale_test_results_are_reported_as_stale():
    state = _historical_state()
    state.metadata["tests_stale"] = True
    state.test_report = {
        "passed": True,
        "tests_run": 5,
        "tests_available": True,
    }

    card = _build_project_result(state)

    assert card["tests_status"] == "stale"
    assert card["tests_stale"] is True


# =========================================================================
# D. a malformed dependency file is not "OK"
# =========================================================================

BROKEN_REQUIREMENTS = """from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def read_root():
    return {"message": "Hello World"}
"""


def test_requirements_containing_python_source_is_rejected():
    """
    `requirements.txt` held the project's Python source and validation
    reported `requirements.txt: OK`. `pip install -r` could never have
    worked with that file.
    """

    ok, message = ValidatorService.validate_requirements(
        BROKEN_REQUIREMENTS
    )

    assert ok is False
    assert "Not a valid requirement line" in message


def test_real_requirements_are_accepted():
    ok, _ = ValidatorService.validate_requirements(
        "fastapi>=0.110\nuvicorn[standard]\npytest\n-r base.txt\n# comment\n"
    )

    assert ok is True


def test_empty_requirements_is_rejected():
    ok, message = ValidatorService.validate_requirements(
        "\n\n# only a comment\n"
    )

    assert ok is False
    assert "No dependency requirement" in message


def test_validator_fails_a_broken_requirements_file(tmp_path):
    from services.service_container import ServiceContainer
    from agents.validator_agent import ValidatorAgent

    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI\n\napp = FastAPI()\n",
        encoding="utf-8",
    )
    (tmp_path / "requirements.txt").write_text(
        BROKEN_REQUIREMENTS, encoding="utf-8"
    )

    state = AgentState(user_request="Build it.")
    state.metadata = {"workspace": str(tmp_path)}
    state.generated_files = ["main.py", "requirements.txt"]

    result = ValidatorAgent(ServiceContainer()).execute(state)

    assert result.validation_report["passed"] is False
    assert any(
        "requirements.txt" in detail
        for detail in result.validation_report["details"]
    )
    assert result.status == "validation_failed"


def test_validator_accepts_a_real_requirements_file(tmp_path):
    from services.service_container import ServiceContainer
    from agents.validator_agent import ValidatorAgent

    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI\n\napp = FastAPI()\n",
        encoding="utf-8",
    )
    (tmp_path / "requirements.txt").write_text(
        "fastapi\nuvicorn\n", encoding="utf-8"
    )

    state = AgentState(user_request="Build it.")
    state.metadata = {"workspace": str(tmp_path)}
    state.generated_files = ["main.py", "requirements.txt"]

    result = ValidatorAgent(ServiceContainer()).execute(state)

    assert result.validation_report["passed"] is True


# =========================================================================
# A missing test runner is named, not left as a raw WinError
# =========================================================================


def test_missing_executable_is_recognised():
    missing = SimpleNamespace(
        exit_code=-1,
        stderr="[WinError 2] The system cannot find the file specified",
    )

    assert _runner_missing(missing) is True


def test_a_real_failing_test_run_is_not_treated_as_missing():
    """A non-zero exit from a test runner that did start is a failure."""

    failing = SimpleNamespace(
        exit_code=1, stderr="2 failed, 1 passed in 0.4s"
    )

    assert _runner_missing(failing) is False


def test_a_timeout_is_not_treated_as_missing():
    timed_out = SimpleNamespace(
        exit_code=-1, stderr="Command timed out after 30 seconds."
    )

    assert _runner_missing(timed_out) is False


def test_test_runner_is_not_installed_explains_itself(tmp_path, monkeypatch):
    """The card must say the runner is missing, not show a WinError."""

    from services import test_runner as tr

    def fake_run(command, cwd=None, **kwargs):
        return SimpleNamespace(
            stdout="",
            stderr=(
                "[WinError 2] The system cannot find the file specified"
            ),
            exit_code=-1,
            duration=0.0,
            success=False,
        )

    monkeypatch.setattr(tr.CommandRunner, "run", staticmethod(fake_run))

    project = ProjectInfo(
        framework="fastapi",
        root=str(tmp_path),
        test_command=["pytest"],
    )

    report = tr.TestRunner.run(project)

    assert report.success is False
    assert report.metadata["test_runner_unavailable"] is True
    assert "pytest" in report.metadata["test_runner"]
    assert "never executed" in report.stderr
    assert "WinError" not in report.stderr


# =========================================================================
# The card never claims work that did not happen
# =========================================================================


def test_fastapi_card_has_no_build_step():
    state = _historical_state()
    state.metadata["review_decision"] = "clean"
    state.metadata["review_sequence"] = 21
    state.metadata["step_sequence"] = 21
    state.project_manifest = None

    card = _build_project_result(state)

    assert card["build_status"] == "not_applicable"
    assert card["build_applicable"] is False
    assert card["build_command"] == ""


def test_fastapi_build_and_run_commands_never_collide():
    state = _historical_state()
    state.metadata["review_decision"] = "clean"
    state.metadata["review_sequence"] = 21
    state.metadata["step_sequence"] = 21

    card = _build_project_result(state)

    assert card["build_command"] != card["run_command"]
    assert card["run_command"] == "uvicorn main:app --reload"


def test_the_five_attempt_card_would_not_be_a_success():
    """
    The historical final state: successful execution, a repair that
    was never re-reviewed, and an exhausted loop.
    """

    state = _historical_state()
    state.status = "fixing_completed"
    state.fix_attempts = 5
    state.metadata.update(
        {
            "needs_fix": True,
            "review_required": True,
            "review_decision": "fix_required",
            "review_sequence": 20,
            "step_sequence": 21,
            "fix_loop_exhausted": True,
        }
    )

    card = _build_project_result(state)

    assert card["success"] is False
    assert card["reviewer_status"] == "stale"