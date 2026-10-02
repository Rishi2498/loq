"""Project Card truthfulness after a repair.

A build that fails on the first attempt and succeeds on the second is
a successful project. The card used to report that exact run with
``success: true``, ``build_success: true`` and two ``npm build
failed`` messages still listed as current ``errors`` -- the same fact
asserted twice, once true and once false.

``state.errors`` is an append-only log and cannot distinguish a
failure that is still true from one a later attempt repaired. The
ledger added to ``AgentState`` records which stage each failure
belongs to, so a later success for that stage retires it: the entry
moves to ``error_history`` and leaves ``errors``.

Tests also pin the three test outcomes the boolean pair cannot
express, and that build, validation, execution, reviewer and test
signals stay independent.
"""

import json
from types import SimpleNamespace

import pytest

from agents.executor_agent import ExecutorAgent
from api.routes import _build_project_result
from models.agent_state import AgentState
from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from services import execution_service as es_module
from services.execution_service import ExecutionService

WINDOWS_NPM = "cmd /c C:\\Program Files\\nodejs\\npm.CMD run dev"


class FakePopen:
    """Never spawns a real process."""

    def __init__(self, alive=True, returncode=0, out="", err=""):
        self._alive = alive
        self.returncode = None if alive else returncode
        self._out = out
        self._err = err

    def poll(self):
        return None if self._alive else self.returncode

    def communicate(self, timeout=None):
        return self._out, self._err

    def terminate(self):
        self._alive = False
        self.returncode = -15

    def kill(self):
        self._alive = False
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


def react_project(tmp_path):
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "app",
                "scripts": {
                    "dev": "vite",
                    "build": "vite build",
                },
            }
        ),
        encoding="utf-8",
    )

    return ProjectInfo(framework="react", root=str(tmp_path))


def passing_build_report():
    return ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": True,
                "exit_code": 0,
            },
            "run": {"command": "npm run dev", "executed": True},
        },
    )


def card_state(
    execution_report=None,
    framework="react",
    tests=None,
    review_decision="clean",
    review_sequence=9,
    step_sequence=9,
):
    state = AgentState(user_request="Build a task tracker in React.")
    state.workspace = "workspace/proj"
    state.metadata = {
        "review_decision": review_decision,
        "review_required": False,
        "review_sequence": review_sequence,
        "step_sequence": step_sequence,
        "attempt_id": "attempt-2",
    }
    state.status = "workflow_completed"
    state.validation_report = {"passed": True}
    state.execution_report = execution_report
    state.execution_success = True
    state.project_info = ProjectInfo(
        framework=framework,
        root="workspace/proj",
        run_command=[["npm", "run", "dev"]],
        install_command=[["npm", "install"]],
    )
    state.test_report = tests if tests is not None else {}
    state.review_report = {"decision": review_decision}
    return state


# ---------------------------------------------------------------------
# A repaired build failure is history, not a current error
# ---------------------------------------------------------------------


def test_repaired_build_failure_is_not_reported_as_a_current_error():
    """The bug: build passed, so no build error may remain current."""

    state = card_state(passing_build_report())

    state.add_error(
        "npm build failed: Build failed in 270ms",
        stage="build",
    )
    state.add_error(
        "Build failed in 270ms",
        stage="build",
    )

    # The Fixer repaired it and the Executor rebuilt cleanly.
    state.resolve_errors("build")

    card = _build_project_result(state)

    assert card["build_success"] is True
    assert card["build_exit_code"] == 0
    assert card["success"] is True
    assert card["errors"] == []

    # The failure is preserved as history, not deleted.
    assert len(card["error_history"]) == 2
    assert any(
        "npm build failed" in message
        for message in card["error_history"]
    )
    assert card["resolved_errors"] == card["error_history"]


def test_ledger_keeps_the_append_only_log_intact():
    """Resolution moves an error between lists; it never erases it."""

    state = card_state(passing_build_report())

    state.add_error("npm build failed", stage="build")
    state.resolve_errors("build")

    assert state.errors == ["npm build failed"]
    assert state.error_records[0]["resolved"] is True


def test_a_failed_build_keeps_its_error_unresolved():
    """A build that never succeeded leaves its error outstanding."""

    failing = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": False,
                "exit_code": 1,
            },
            "run": {"command": "npm run dev", "executed": True},
        },
    )

    state = card_state(failing)
    state.execution_success = False
    state.add_error(
        "npm build failed: Build failed in 270ms",
        stage="build",
    )

    card = _build_project_result(state)

    assert card["build_success"] is False
    assert card["success"] is False
    assert any(
        "npm build failed" in message
        for message in card["errors"]
    )


def test_resolving_a_build_does_not_retire_an_execution_failure():
    """Stages are independent: a green build is not a green launch."""

    state = card_state(passing_build_report())

    state.add_error("npm build failed", stage="build")
    state.add_error("server never became ready", stage="execution")

    state.resolve_errors("build")

    assert state.unresolved_errors() == [
        "server never became ready"
    ]

    card = _build_project_result(state)

    assert card["build_success"] is True
    assert "npm build failed" not in card["errors"]
    assert "server never became ready" in card["errors"]


def test_legacy_state_without_a_ledger_keeps_its_errors_current():
    """State restored from disk has `errors` but no provenance."""

    state = card_state(passing_build_report())
    state.errors = ['npm error Missing script: "start"']

    card = _build_project_result(state)

    # Nothing proves it was repaired, so it is not claimed as history.
    assert card["errors"] == [
        'npm error Missing script: "start"'
    ]
    assert card["error_history"] == [
        'npm error Missing script: "start"'
    ]
    assert card["success"] is True


def test_validation_failure_is_resolved_by_a_later_passing_run():
    state = card_state(passing_build_report())

    state.add_error(
        "Validation failed: App.jsx missing",
        stage="validation",
    )
    assert _build_project_result(state)["errors"]

    state.validation_report = {"passed": True}
    state.resolve_errors("validation")

    card = _build_project_result(state)

    assert card["validation_passed"] is True
    assert card["errors"] == []
    assert "Validation failed: App.jsx missing" in card[
        "error_history"
    ]


# ---------------------------------------------------------------------
# No tests is not failed tests
# ---------------------------------------------------------------------


def test_no_suite_reports_not_available_rather_than_failure():
    """`tests_passed: false` here meant "nothing ran", not "failed"."""

    no_suite = {
        "passed": False,
        "skipped": False,
        "tests_run": 0,
        "tests_available": False,
        "needs_tests": True,
        "test_files": [],
        "reason": (
            "No automated test suite in this project. "
            "Tests did not run."
        ),
    }

    card = _build_project_result(
        card_state(passing_build_report(), tests=no_suite)
    )

    assert card["tests_status"] == "not_available"
    assert card["tests_available"] is False
    assert card["tests_run"] == 0
    # A build that works is not a failure just because tests did not run.
    assert card["build_success"] is True
    assert card["success"] is True


def test_a_real_test_failure_is_reported_as_failed():
    card = _build_project_result(
        card_state(
            passing_build_report(),
            tests={
                "passed": False,
                "tests_run": 3,
                "tests_available": True,
            },
        )
    )

    assert card["tests_status"] == "failed"
    assert card["tests_available"] is True
    assert card["tests_run"] == 3


def test_a_passing_suite_is_reported_as_passed():
    card = _build_project_result(
        card_state(
            passing_build_report(),
            tests={
                "passed": True,
                "tests_run": 12,
                "tests_available": True,
            },
        )
    )

    assert card["tests_status"] == "passed"
    assert card["tests_passed"] is True


def test_a_configured_runner_that_ran_nothing_is_not_run():
    """A `test` script exists but collected zero tests."""

    card = _build_project_result(
        card_state(
            passing_build_report(),
            tests={
                "passed": False,
                "tests_run": 0,
                "tests_available": True,
                "reason": (
                    "A 'test' script is declared but no test "
                    "files were found; tests did not run."
                ),
            },
        )
    )

    assert card["tests_status"] == "not_run"
    assert card["tests_available"] is True


def test_tests_status_defaults_when_the_tester_never_ran():
    card = _build_project_result(card_state(passing_build_report()))

    assert card["tests_status"] == "not_available"
    assert card["tests_run"] == 0


def test_test_status_does_not_follow_the_build_result():
    """Build and tests are independent signals."""

    failing_build = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": False,
                "exit_code": 1,
            },
            "run": {"command": "npm run dev", "executed": True},
        },
    )

    card = _build_project_result(
        card_state(
            failing_build,
            tests={
                "passed": True,
                "tests_run": 9,
                "tests_available": True,
            },
        )
    )

    assert card["build_success"] is False
    assert card["tests_status"] == "passed"
    assert card["tests_passed"] is True
    assert card["success"] is False


# ---------------------------------------------------------------------
# The card is internally consistent
# ---------------------------------------------------------------------


def test_successful_card_reports_no_outstanding_errors():
    card = _build_project_result(
        card_state(
            passing_build_report(),
            tests={
                "passed": True,
                "tests_run": 4,
                "tests_available": True,
            },
        )
    )

    assert card["success"] is True
    assert card["errors"] == []
    assert card["build_success"] is True
    assert card["validation_passed"] is True
    assert card["execution_success"] is True
    assert card["reviewer_status"] == "completed"
    assert card["tests_status"] == "passed"


def test_no_success_is_reported_with_a_failed_build():
    report = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": False,
                "exit_code": 1,
            }
        },
    )

    card = _build_project_result(card_state(report))

    assert card["success"] is False
    assert card["build_success"] is False


def test_no_success_is_reported_with_a_failed_validation():
    state = card_state(passing_build_report())
    state.validation_report = {"passed": False}

    card = _build_project_result(state)

    assert card["success"] is False
    assert card["validation_passed"] is False


def test_build_command_never_names_the_dev_server():
    card = _build_project_result(card_state(passing_build_report()))

    assert card["build_command"] == "npm run build"
    assert card["run_command"] == "npm run dev"


# ---------------------------------------------------------------------
# Executor: the stage of a failure is read from the report
# ---------------------------------------------------------------------


def test_a_failed_build_is_tagged_as_a_build_failure(monkeypatch, tmp_path):
    project = react_project(tmp_path)

    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "install",
        staticmethod(lambda p: []),
    )
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "build",
        staticmethod(
            lambda p: [
                SimpleNamespace(
                    success=False,
                    exit_code=1,
                    stdout="",
                    stderr="Build failed in 270ms",
                )
            ]
        ),
    )

    report = ExecutionService.execute(project)

    state = card_state(passing_build_report())
    state.execution_report = report
    state.execution_success = False

    agent = ExecutorAgent.__new__(ExecutorAgent)

    agent._record_execution_error(
        state,
        "npm build failed: Build failed in 270ms",
    )

    assert state.error_records[0]["stage"] == "build"


def test_a_launch_failure_is_tagged_as_execution(monkeypatch, tmp_path):
    project = react_project(tmp_path)

    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "install",
        staticmethod(lambda p: []),
    )
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "build",
        staticmethod(
            lambda p: [
                SimpleNamespace(
                    success=True, exit_code=0, stdout="", stderr=""
                )
            ]
        ),
    )
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "run",
        staticmethod(lambda p: FakePopen(alive=False, returncode=1)),
    )
    monkeypatch.setattr(
        es_module.CommandRunner,
        "wait_for_startup",
        staticmethod(
            lambda process, port=None: (False, "", "connection refused")
        ),
    )

    report = ExecutionService.execute(project)

    state = card_state(passing_build_report())
    state.execution_report = report

    agent = ExecutorAgent.__new__(ExecutorAgent)
    agent._record_execution_error(state, "connection refused")

    assert state.error_records[0]["stage"] == "execution"


def test_a_successful_run_retires_the_failures_it_repaired():
    """The whole point: a repair must retire what it repaired."""

    state = card_state(passing_build_report())

    agent = ExecutorAgent.__new__(ExecutorAgent)

    failed_build = ExecutionReport(
        success=False,
        exit_code=1,
        command="npm run build",
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": False,
                "exit_code": 1,
            }
        },
    )

    state.execution_report = failed_build
    agent._record_execution_error(
        state,
        "npm build failed: Build failed in 270ms",
    )

    assert len(state.unresolved_errors()) == 1

    # The Fixer repaired it; the Executor now reports success.
    state.execution_report = passing_build_report()
    state.execution_success = True
    agent._resolve_repaired_errors(state)

    card = _build_project_result(state)

    assert card["errors"] == []
    assert card["success"] is True
    assert "npm build failed: Build failed in 270ms" in card[
        "error_history"
    ]


# ---------------------------------------------------------------------
# Ledger mechanics
# ---------------------------------------------------------------------


def test_record_error_is_idempotent_for_the_same_message():
    state = AgentState(user_request="x")

    state.record_error("same message")
    state.record_error("same message")

    assert len(state.error_records) == 1


def test_resolving_one_stage_leaves_the_others_alone():
    state = AgentState(user_request="x")

    state.add_error("build broke", stage="build")
    state.add_error("install broke", stage="install")

    assert state.resolve_errors("build") == 1

    assert state.unresolved_errors() == ["install broke"]


def test_resolve_reports_how_many_entries_it_retired():
    state = AgentState(user_request="x")

    state.add_error("a", stage="build")
    state.add_error("b", stage="build")
    state.add_error("c", stage="execution")

    assert state.resolve_errors("build") == 2
    # A second call has nothing left to retire.
    assert state.resolve_errors("build") == 0


@pytest.mark.parametrize(
    "stage,expected",
    [
        ("build", "build"),
        ("execution", "execution"),
        ("validation", "validation"),
        ("install", "install"),
        ("scaffold", "scaffold"),
        ("fix", "fix"),
        ("tests", "tests"),
        ("general", "general"),
    ],
)
def test_unresolved_errors_can_be_filtered_by_stage(stage, expected):
    state = AgentState(user_request="x")

    state.add_error("only one", stage=stage)

    assert state.unresolved_errors(stage=expected) == ["only one"]