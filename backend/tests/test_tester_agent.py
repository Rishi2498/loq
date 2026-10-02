"""Regression: Tester must actually discover and execute test files."""
from unittest.mock import MagicMock

import pytest

from agents.tester_agent import TesterAgent
from models.agent_state import AgentState

PASSING_TEST = '''
def test_ok():
    assert 1 + 1 == 2
'''

FAILING_TEST = '''
def test_bad():
    assert 1 + 1 == 3
'''


@pytest.fixture
def services():
    return MagicMock()


def make_state(workspace):
    state = AgentState()
    state.user_request = "Run tests."
    state.status = "coding_completed"
    state.metadata = {"workspace": str(workspace)}
    return state


def test_discovers_and_executes_generated_test_file(services, tmp_path):
    (tmp_path / "test_app.py").write_text(PASSING_TEST, encoding="utf-8")

    updated = TesterAgent(services).execute(make_state(tmp_path))

    assert updated.status == "testing_completed"
    assert updated.test_report["passed"] is True
    assert updated.test_report["tests_run"] >= 1
    assert "test_app.py" in updated.test_report["test_files"]


def test_reports_failure_when_no_tests_discovered(services, tmp_path):
    updated = TesterAgent(services).execute(make_state(tmp_path))

    assert updated.test_report["passed"] is False
    assert updated.test_report["tests_run"] == 0
    assert updated.test_report.get("needs_tests") is True


def test_reports_failure_for_failing_tests(services, tmp_path):
    (tmp_path / "test_app.py").write_text(FAILING_TEST, encoding="utf-8")

    updated = TesterAgent(services).execute(make_state(tmp_path))

    assert updated.test_report["passed"] is False
    assert updated.test_report["tests_run"] >= 1
