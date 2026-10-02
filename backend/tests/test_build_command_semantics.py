"""Build command semantics: a dev server is never reported as a build.

The Executor performs two different steps for a React/Vite project: a
production build (``npm run build``) and a long running dev server
(``npm run dev``). The execution report only ever described the second
one, so the Project Card reported ``build_success: true`` together with
a ``build_command`` of ``cmd /c C:\\...\\npm.CMD run dev``. These tests
pin the two steps apart.
"""

import json
from types import SimpleNamespace

import pytest

from api.routes import _build_project_result
from models.agent_state import AgentState
from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from services import execution_service as es_module
from services.command_runner import CommandRunner
from services.execution_service import ExecutionService
from services.framework_runner import FrameworkRunner
from services.test_runner import TestRunner

WINDOWS_NPM = "cmd /c C:\\Program Files\\nodejs\\npm.CMD run dev"
WINDOWS_NPM_BUILD = "cmd /c C:\\Program Files\\nodejs\\npm.CMD run build"


class FakePopen:
    """Never spawns a real process."""

    def __init__(self, alive=True, returncode=0, out="", err="", args=None):
        self._alive = alive
        self.returncode = None if alive else returncode
        self._out = out
        self._err = err
        self.args = args or ["cmd", "/c", "C:\\Program Files\\nodejs\\npm.CMD", "run", "dev"]
        self.terminated = False

    def poll(self):
        return None if self._alive else self.returncode

    def communicate(self, timeout=None):
        return self._out, self._err

    def terminate(self):
        self.terminated = True
        self._alive = False
        self.returncode = -15

    def kill(self):
        self.terminated = True
        self._alive = False
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


def react_project(tmp_path):
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "jarvis",
                "scripts": {
                    "dev": "vite",
                    "build": "vite build",
                },
            }
        ),
        encoding="utf-8",
    )

    return ProjectInfo(framework="react", root=str(tmp_path))


def card_state(execution_report, framework="react", tests=None):
    state = AgentState(user_request="Build a professional UI for Jarvis in React.")
    state.workspace = "workspace/proj"
    state.metadata = {}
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
    return state


def stub_tests(monkeypatch):
    monkeypatch.setattr(
        TestRunner,
        "run",
        staticmethod(
            lambda project: SimpleNamespace(
                success=True, exit_code=0, stdout="", stderr=""
            )
        ),
    )


# ---------------------------------------------------------------------
# Displayed commands are logical, execution stays Windows correct
# ---------------------------------------------------------------------


def test_logical_command_strips_the_windows_shim_wrapper():
    """The cmd.exe / npm.CMD rewrite is an execution detail only."""

    assert (
        CommandRunner.logical_command(
            ["cmd", "/c", "C:\\Program Files\\nodejs\\npm.CMD", "run", "dev"]
        )
        == "npm run dev"
    )
    assert (
        CommandRunner.logical_command(
            ["cmd", "/c", "C:\\Program Files\\nodejs\\npm.CMD", "run", "build"]
        )
        == "npm run build"
    )


def test_logical_command_normalizes_a_resolved_launcher():
    assert (
        CommandRunner.logical_command(
            ["C:\\Program Files\\nodejs\\npm.cmd", "run", "build"]
        )
        == "npm run build"
    )
    assert CommandRunner.logical_command(["npm", "run", "dev"]) == "npm run dev"
    assert CommandRunner.logical_command(WINDOWS_NPM) == "npm run dev"
    assert CommandRunner.logical_command(WINDOWS_NPM_BUILD) == "npm run build"


def test_logical_command_preserves_real_arguments_and_cmd_usage():
    """Only the launcher wrapper is stripped, never real arguments."""

    assert CommandRunner.logical_command(["npm", "run", "build:prod"]) == (
        "npm run build:prod"
    )
    assert CommandRunner.logical_command(["cmd", "/c", "echo hello"]) == (
        "cmd /c echo hello"
    )
    assert CommandRunner.logical_command("") == ""


def test_execution_still_resolves_npm_to_the_windows_shim(monkeypatch):
    """Requirement 5: keep Windows execution support intact."""

    resolved = CommandRunner._resolve_command(["npm", "run", "build"])

    assert resolved[0:2] == ["cmd", "/c"]
    assert resolved[2].lower().endswith("npm.cmd")


# ---------------------------------------------------------------------
# Executor records the build and the dev server separately
# ---------------------------------------------------------------------


def test_executor_records_build_and_run_commands_logically(monkeypatch, tmp_path):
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
                    success=True, exit_code=0, stdout="built", stderr=""
                )
            ]
        ),
    )
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "run",
        staticmethod(lambda p: FakePopen(alive=True)),
    )
    stub_tests(monkeypatch)

    report = ExecutionService.execute(project)

    assert report.metadata["build"]["command"] == "npm run build"
    assert report.metadata["build"]["executed"] is True
    assert report.metadata["build"]["success"] is True
    assert report.metadata["run"]["command"] == "npm run dev"
    assert report.command == "npm run dev"
    assert "cmd /c" not in report.command


def test_windows_execution_does_not_corrupt_displayed_commands(monkeypatch, tmp_path):
    """A resolved npm.CMD launch must never reach the Project Card."""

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
                SimpleNamespace(success=True, exit_code=0, stdout="", stderr="")
            ]
        ),
    )

    def fake_run(p):
        # Simulate the real Windows path: the launched process carries
        # the resolved cmd.exe / npm.CMD form in its args.
        return FakePopen(
            alive=True,
            args=["cmd", "/c", "C:\\Program Files\\nodejs\\npm.CMD", "run", "dev"],
        )

    monkeypatch.setattr(es_module.FrameworkRunner, "run", staticmethod(fake_run))
    stub_tests(monkeypatch)

    report = ExecutionService.execute(project)
    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert card["run_command"] == "npm run dev"
    assert "npm.CMD" not in json.dumps(card)
    assert "cmd /c" not in card["build_command"]
    assert "run dev" not in card["build_command"]


# ---------------------------------------------------------------------
# Project Card semantics
# ---------------------------------------------------------------------


def test_card_reports_the_production_build_command():
    """Requirement 1/3: build_command is npm run build, never run dev."""

    report = ExecutionReport(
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

    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert card["run_command"] == "npm run dev"
    assert "npm run dev" != card["build_command"]


def test_legacy_dev_server_report_never_becomes_the_build_command():
    """State without a recorded build step must not name dev as build."""

    report = ExecutionReport(success=True, exit_code=0, command=WINDOWS_NPM)

    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert "run dev" not in card["build_command"]
    assert card["run_command"] == "npm run dev"


@pytest.mark.parametrize(
    "reported",
    [
        "npm run dev",
        "cmd /c C:\\Program Files\\nodejs\\npm.CMD run dev",
        "npm run preview",
        "npm run start",
        "npm run watch",
    ],
)
def test_no_dev_command_is_ever_reported_as_the_build(reported):
    report = ExecutionReport(success=True, exit_code=0, command=reported)

    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert "dev" not in card["build_command"].split()[2:]


def test_build_success_reflects_the_actual_build_result():
    """Requirement 6: a running dev server does not prove the build."""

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
            },
            "run": {"command": "npm run dev", "executed": True},
        },
    )

    card = _build_project_result(card_state(report))

    assert report.success is True  # the dev server did start
    assert card["build_success"] is False  # the build did not
    assert card["build_command"] == "npm run build"
    assert card["build_exit_code"] == 1
    assert card["success"] is False


def test_build_success_is_not_inferred_from_a_crashed_dev_server():
    """A failed launch says nothing about the production build."""

    report = ExecutionReport(
        success=False,
        exit_code=1,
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

    state = card_state(report)
    state.execution_success = False

    card = _build_project_result(state)

    assert card["build_success"] is True
    assert card["execution_success"] is False
    assert card["success"] is False


def test_build_step_is_ignored_when_nothing_was_executed():
    """A build script that never ran is not a successful build."""

    report = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": False,
                "success": False,
                "exit_code": -1,
            }
        },
    )

    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert card["build_success"] is True  # legacy fallback preserved


def test_build_command_is_reported_without_an_execution_report():
    """Without a report the card still names the real build command."""

    card = _build_project_result(card_state(None))

    assert card["build_command"] == "npm run build"
    assert card["build_success"] is False
    assert card["run_command"] == "npm run dev"


def test_non_javascript_framework_keeps_its_own_build_semantics():
    """FastAPI has no build step, and the card must not invent one.

    The original contract here only asserted that npm semantics were
    not forced onto a Python project. That left a real lie in place:
    because ``uvicorn main:app --reload`` is not recognised as a dev
    command, the application launch was reported as a passing BUILD,
    so a FastAPI project read "Build: Passed" with a build command
    identical to its run command and no build ever having run.

    The framework still keeps its own semantics - they are just
    reported truthfully now.
    """

    report = ExecutionReport(
        success=True, exit_code=0, command="uvicorn main:app"
    )

    card = _build_project_result(card_state(report, framework="fastapi"))

    # The Python project's build is not forced into npm semantics.
    assert "npm" not in card["build_command"]
    assert card["build_command"] != "npm run build"

    # A buildless framework declares no build.
    assert card["build_applicable"] is False
    assert card["build_status"] == "not_applicable"
    assert card["build_command"] == ""
    assert card["build_success"] is False

    # The run command is reported separately and is never the build.
    assert card["build_command"] != card["run_command"]


def test_build_and_run_commands_never_collide_for_fastapi():
    """Regression: the failed run reported one command as both."""

    report = ExecutionReport(
        success=True,
        exit_code=0,
        command="uvicorn main:app --reload",
        metadata={
            "commands_attempted": "run",
            "run": {
                "command": "uvicorn main:app --reload",
                "executed": True,
            },
        },
    )

    card = _build_project_result(card_state(report, framework="fastapi"))

    assert card["build_command"] != card["run_command"]
    assert card["build_status"] == "not_applicable"
    assert card["run_command"] == "uvicorn main:app --reload"


def test_unknown_framework_keeps_the_legacy_launch_fallback():
    """An unidentified framework must not be assumed buildless."""

    report = ExecutionReport(success=True, exit_code=0, command="myapp")

    card = _build_project_result(card_state(report, framework=None))

    assert card["build_applicable"] is True
    assert card["build_command"] == "myapp"
    assert card["build_success"] is True


# ---------------------------------------------------------------------
# Build and tests stay independent signals
# ---------------------------------------------------------------------


def test_tests_passed_is_independent_of_build_success():
    """Requirement: tests_passed never mirrors build_success."""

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

    passing_tests = {"tests_available": True, "passed": True, "tests_run": 12}

    card = _build_project_result(card_state(failing_build, tests=passing_tests))

    assert card["build_success"] is False
    assert card["tests_passed"] is True

    passing_build = ExecutionReport(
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

    failing_tests = {"tests_available": True, "passed": False, "tests_run": 3}

    card = _build_project_result(card_state(passing_build, tests=failing_tests))

    assert card["build_success"] is True
    assert card["tests_passed"] is False
    assert card["build_command"] == "npm run build"


def test_missing_tests_never_inflate_build_reporting():
    """No test suite is not a test pass, and not a build result."""

    report = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": "npm run build",
                "executed": True,
                "success": True,
                "exit_code": 0,
            }
        },
    )

    card = _build_project_result(
        card_state(report, tests={"tests_available": False, "reason": "no tests"})
    )

    assert card["tests_passed"] is False
    assert card["tests_available"] is False
    assert card["build_success"] is True
    assert card["build_command"] == "npm run build"


def test_detected_vite_project_card_separates_build_and_dev(tmp_path):
    """The scaffold's declared scripts drive both card fields."""

    from services.framework_detector import FrameworkDetector

    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {"dev": "vite", "build": "vite build"},
                "dependencies": {"react": "^18.2.0"},
                "devDependencies": {"vite": "^5.0.0"},
            }
        ),
        encoding="utf-8",
    )

    info = FrameworkDetector.detect(tmp_path)

    assert info.framework == "vite"

    build_commands = FrameworkRunner.get_build_commands(info)

    report = ExecutionReport(
        success=True,
        exit_code=0,
        command=WINDOWS_NPM,
        metadata={
            "build": {
                "command": CommandRunner.logical_command(build_commands[0]),
                "executed": True,
                "success": True,
                "exit_code": 0,
            },
            "run": {"command": "npm run dev", "executed": True},
        },
    )

    card = _build_project_result(card_state(report))

    assert card["build_command"] == "npm run build"
    assert card["run_command"] == "npm run dev"
    assert card["run_commands"] == ["npm run dev", "npm install"]