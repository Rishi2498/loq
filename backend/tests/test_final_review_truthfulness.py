"""Regressions for the defects found by the real end-to-end run.

The historical run (`workspace/20260928_141919`) ended as
`Fixer -> Executor -> workflow_completed` with `needs_fix=True`: the
repaired build was never reviewed, and the Project Card and the SSE
`success` flag disagreed with each other and with the state.

Contracts pinned here:
    1. A repair always owes a final review before the workflow ends.
    2. The Reviewer records a decision that describes the current state.
    3. The Project Card / SSE result describe the final state only.
    4. npm run/test commands are only produced when declared.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from agents.memory_aware_agent import MemoryAwareAgent
from agents.tester_agent import TesterAgent
from api.routes import (
    _build_project_result,
    _completion_event,
)
from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.state_manager import StateManager
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase
from models.execution_report import ExecutionReport
from models.task import Task
from models.project_info import ProjectInfo
from services.framework_runner import FrameworkRunner


def make_task(task_id, agent, depends_on=None, status="pending"):
    return Task(
        id=task_id,
        title=f"{agent} work",
        description="d",
        objective="o",
        agent=agent,
        priority="High",
        complexity="Medium",
        estimated_duration="5m",
        depends_on=list(depends_on or []),
        required_context=[],
        required_files=[],
        required_tools=[],
        validation="v",
        expected_output="e",
        failure_recovery="f",
        success_criteria="s",
        status=status,
    )


def make_plan(tasks):
    return ExecutionPlan(
        request_type="create_project",
        summary="s",
        goal="g",
        overall_complexity="medium",
        estimated_duration="1h",
        requires_memory=True,
        requires_browser=False,
        requires_repository_scan=True,
        requires_existing_code=False,
        missing_information=[],
        assumptions=[],
        risks=[],
        phases=[Phase(phase=1, name="Build", tasks=tasks)],
    )


# Every task already consumed: the Reviewer ran once and its DAG task
# is marked completed, exactly like the historical run.
def drained_plan():
    return make_plan(
        [
            make_task("task_executor", "Executor", status="completed"),
            make_task("task_reviewer", "Reviewer", status="completed"),
        ]
    )


class FakeAgent:
    def __init__(self, name, fn):
        self.name = name
        self._fn = fn

    def execute(self, state):
        return self._fn(state)


def make_controller(agents, max_fix_loops=3):
    pipeline = AgentPipeline.__new__(AgentPipeline)
    pipeline._agents = {}
    pipeline._order = []
    pipeline.services = None
    for agent in agents:
        pipeline.register(agent)

    controller = ExecutionController(
        pipeline=pipeline,
        router=WorkflowRouter(),
        state_manager=StateManager(),
    )
    controller.max_iterations = 40
    controller.max_fix_loops = max_fix_loops
    return controller


# =========================================================================
# 1. the repair loop must end on a reviewed result
# =========================================================================


def test_execution_after_a_repair_still_requires_review():
    """Router: a repaired build is never finished without a review."""

    state = AgentState(user_request="Build it.")
    state.status = "execution_completed"
    state.execution_success = True
    state.execution_plan = drained_plan()
    state.metadata = {
        "review_required": True,
        "needs_fix": True,
    }

    assert (
        WorkflowRouter().next_agent(state) == "Reviewer"
    ), "the repaired build was promoted without a final review"


def test_no_repair_keeps_the_existing_routing():
    """A build nobody repaired is unaffected by the review gate."""

    state = AgentState(user_request="Build it.")
    state.status = "execution_completed"
    state.execution_success = True
    state.execution_plan = drained_plan()
    state.metadata = {"review_required": False, "needs_fix": False}

    assert WorkflowRouter().next_agent(state) is None


def start_plan():
    return make_plan(
        [
            make_task("task_executor", "Executor"),
            make_task(
                "task_reviewer", "Reviewer", ["task_executor"]
            ),
        ]
    )


def _repair_cycle_state(tmp_path):
    state = AgentState(user_request="Build it.")
    state.status = "initialized"
    state.metadata = {"workspace": str(tmp_path)}
    state.workspace = str(tmp_path)
    state.execution_plan = start_plan()
    return state


def test_historical_workflow_history_ends_on_a_review(tmp_path):
    """
    Reproduces the recorded E2E history.

    Executor(fail) -> Reviewer(fix) -> Fixer -> Executor(fail) ->
    Reviewer(fix) -> Fixer -> Executor(success) -> Reviewer(clean).
    The old code stopped after the last Executor and reported the
    workflow complete with `needs_fix=True`.
    """

    calls: list[str] = []
    executor_attempts = {"n": 0}

    def executor(state):
        calls.append("Executor")
        executor_attempts["n"] += 1
        succeeded = executor_attempts["n"] > 2
        state.execution_report = ExecutionReport(
            success=succeeded,
            exit_code=0 if succeeded else 1,
            stderr="" if succeeded else "boom",
        )
        state.execution_success = succeeded
        state.status = (
            "execution_completed" if succeeded else "retry_required"
        )
        return state

    def reviewer(state):
        calls.append("Reviewer")
        state.review_report = {
            "root_cause": "missing import",
            "affected_files": [],
            "fix_strategy": (
                "add the import"
                if not state.execution_success
                else "No fix required"
            ),
            "confidence": 0.9,
        }
        if state.execution_success:
            state.status = "workflow_completed"
            state.metadata["needs_fix"] = False
            state.metadata["recovery_agent"] = None
        else:
            state.status = "fix_required"
            state.metadata["needs_fix"] = True
        state.metadata["review_decision"] = (
            "clean" if state.execution_success else "fix_required"
        )
        state.metadata["review_required"] = False
        return state

    def fixer(state):
        calls.append("Fixer")
        state.fix_attempts += 1
        state.status = "fixing_completed"
        state.metadata["needs_reexecution"] = True
        state.metadata["review_required"] = True
        return state

    controller = make_controller(
        [
            FakeAgent("Executor", executor),
            FakeAgent("Reviewer", reviewer),
            FakeAgent("Fixer", fixer),
        ]
    )

    result = controller.execute(_repair_cycle_state(tmp_path))

    assert calls == [
        "Executor",
        "Reviewer",
        "Fixer",
        "Executor",
        "Reviewer",
        "Fixer",
        "Executor",
        "Reviewer",
    ], f"unexpected history: {calls}"

    assert result.status == "workflow_completed"
    assert result.metadata["needs_fix"] is False
    assert result.metadata["review_required"] is False
    assert calls[-1] == "Reviewer", (
        "the workflow ended without reviewing the repaired build"
    )
    assert calls.index("Reviewer", calls.index("Executor", 6)) > 6


def test_repair_loop_is_still_bounded(tmp_path):
    """The final-review gate must not create an endless repair loop."""

    calls: list[str] = []

    def executor(state):
        calls.append("Executor")
        state.execution_report = ExecutionReport(
            success=False, exit_code=1, stderr="still broken"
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
        return state

    controller = make_controller(
        [
            FakeAgent("Executor", executor),
            FakeAgent("Reviewer", reviewer),
            FakeAgent("Fixer", fixer),
        ],
        max_fix_loops=2,
    )

    result = controller.execute(_repair_cycle_state(tmp_path))

    assert result.status == "workflow_failed"
    assert result.metadata["fix_loop_exhausted"] is True
    assert calls.count("Fixer") == 2


# =========================================================================
# 2. ReviewerAgent records a decision that matches the state
# =========================================================================

CLEAN_REVIEW = {
    "root_cause": "No failures detected",
    "affected_files": [],
    "fix_strategy": "No fix required",
    "confidence": 0.95,
}

FIX_REVIEW = {
    "root_cause": "Missing import",
    "affected_files": [],
    "fix_strategy": "Add the import",
    "confidence": 0.95,
}


def _run_reviewer(state, review):
    from agents.reviewer_agent import ReviewerAgent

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


def _review_input(**metadata):
    state = AgentState()
    state.user_request = "Build it."
    state.metadata = dict(metadata)
    state.generated_files = []
    return state


def test_reviewer_records_a_clean_decision():
    state = _review_input(step_sequence=7)
    state.execution_report = ExecutionReport(
        success=True, exit_code=0
    )

    result = _run_reviewer(state, CLEAN_REVIEW)

    assert result.status == "workflow_completed"
    assert result.metadata["review_decision"] == "clean"
    assert result.metadata["review_sequence"] == 7
    assert result.metadata["review_required"] is not True
    assert (
        _build_project_result(result)["reviewer_status"]
        == "completed"
    )


def test_reviewer_records_a_fix_decision_and_answers_the_request():
    state = _review_input(step_sequence=7, review_required=True)
    state.execution_report = ExecutionReport(
        success=False, exit_code=1
    )

    result = _run_reviewer(state, FIX_REVIEW)

    assert result.status == "fix_required"
    assert result.metadata["review_decision"] == "fix_required"
    assert result.metadata["review_sequence"] == 7
    assert result.metadata["needs_fix"] is True
    # The pending review has now been performed.
    assert result.metadata["review_required"] is False


def test_reviewer_low_confidence_is_reported_as_human_review():
    review = dict(CLEAN_REVIEW, confidence=0.1)

    result = _run_reviewer(_review_input(step_sequence=3), review)

    assert result.status == "human_review_required"
    assert (
        _build_project_result(result)["success"] is False
    ), "a human-review project must never be reported as a success"


# =========================================================================
# 3. Project Card + SSE describe the final state
# =========================================================================


def finished_state(**metadata):
    state = AgentState(
        user_request="Build a professional UI for Jarvis in React."
    )
    state.workspace = "workspace/proj"
    state.metadata = dict(metadata)
    state.status = "workflow_completed"
    state.validation_report = {"passed": True}
    state.execution_report = ExecutionReport(
        success=True, exit_code=0, command=["npm", "run", "build"]
    )
    state.execution_success = True
    state.review_report = dict(CLEAN_REVIEW)
    return state


def test_unreviewed_repair_is_never_a_success():
    """
    The historical final state: repaired, executed, promoted to a
    completed workflow, but never reviewed.
    """

    state = finished_state(
        review_required=True,
        needs_fix=True,
        step_sequence=13,
        review_sequence=9,
    )

    result = _build_project_result(state)

    assert result["reviewer_status"] == "stale"
    assert result["success"] is False


def test_stale_review_after_a_later_agent_run_is_stale():
    state = finished_state(
        review_decision="clean",
        review_sequence=4,
        step_sequence=9,
    )

    result = _build_project_result(state)

    assert result["reviewer_status"] == "stale"
    assert result["success"] is False


def test_current_clean_review_succeeds_despite_repaired_errors():
    """
    Errors recorded by earlier attempts stay visible, but they never
    decide the final outcome: the repair fixed what they described.
    """

    state = finished_state(
        review_decision="clean",
        review_required=False,
        review_sequence=9,
        step_sequence=9,
    )
    state.errors = [
        'npm error Missing script: "start"',
        "'rm' is not recognized as an internal or external command",
    ]

    result = _build_project_result(state)

    assert result["reviewer_status"] == "completed"
    assert result["success"] is True
    assert len(result["errors"]) == 2


def test_fix_required_review_is_not_a_success():
    state = finished_state(
        review_decision="fix_required",
        review_sequence=9,
        step_sequence=9,
    )

    result = _build_project_result(state)

    assert result["reviewer_status"] == "fix_required"
    assert result["success"] is False


def test_failed_execution_is_not_a_success_even_when_reviewed_clean():
    state = finished_state(
        review_decision="clean",
        review_sequence=9,
        step_sequence=9,
    )
    state.execution_report = ExecutionReport(
        success=False, exit_code=1, command=["npm", "run", "build"]
    )
    state.execution_success = False

    result = _build_project_result(state)

    assert result["reviewer_status"] == "completed"
    assert result["success"] is False


def test_fix_loop_exhaustion_is_not_a_success():
    state = finished_state(
        review_decision="clean",
        review_sequence=9,
        step_sequence=9,
        fix_loop_exhausted=True,
    )

    assert _build_project_result(state)["success"] is False


def test_missing_validation_report_is_not_a_success():
    state = finished_state(
        review_decision="clean",
        review_sequence=9,
        step_sequence=9,
    )
    state.validation_report = {}

    assert _build_project_result(state)["success"] is False


# =========================================================================
# 4. SSE and Project Card are the same fact
# =========================================================================


@pytest.mark.parametrize(
    "metadata",
    [
        {"review_decision": "clean", "review_sequence": 9, "step_sequence": 9},
        {"review_decision": "clean", "review_sequence": 4, "step_sequence": 9},
        {"review_required": True, "needs_fix": True, "step_sequence": 13, "review_sequence": 9},
        {"review_decision": "fix_required", "review_sequence": 9, "step_sequence": 9},
        {},
    ],
)
def test_completion_event_never_contradicts_the_project_card(metadata):
    state = finished_state(**metadata)

    card = _build_project_result(state)
    event = _completion_event(state, card)

    assert event["success"] is card["success"]
    assert event["project"] is card
    assert event["event"] == (
        "completed" if card["success"] else "failed"
    )
    assert event["workspace"] == "workspace/proj"


def test_completion_event_reports_failure_for_the_historical_state():
    """The old stream answered `success: true` for this exact state."""

    state = finished_state(
        review_required=True,
        needs_fix=True,
        step_sequence=13,
        review_sequence=9,
    )
    state.errors = ['npm error Missing script: "start"']

    card = _build_project_result(state)
    event = _completion_event(state, card)

    assert card["success"] is False
    assert event["success"] is False
    assert event["event"] == "failed"


# =========================================================================
# 5. npm commands must exist before they are executed
# =========================================================================


def npm_project(root, framework, scripts):
    (root / "package.json").write_text(
        json.dumps({"scripts": scripts}), encoding="utf-8"
    )
    return ProjectInfo(framework=framework, root=str(root))


def test_vite_scaffold_runs_its_declared_dev_script(tmp_path):
    project = npm_project(
        tmp_path,
        "vite",
        {"dev": "vite", "build": "vite build", "preview": "vite preview"},
    )

    assert FrameworkRunner.get_run_commands(project) == [
        ["npm", "run", "dev"]
    ]


def test_declared_start_script_wins(tmp_path):
    project = npm_project(
        tmp_path,
        "react",
        {"start": "vite", "dev": "vite", "build": "vite build"},
    )

    assert FrameworkRunner.get_run_commands(project) == [
        ["npm", "start"]
    ]


def test_project_without_a_run_script_never_gets_npm_start(tmp_path):
    """
    `npm error Missing script: "start"` came from inventing a script
    the project never declared.
    """

    project = npm_project(tmp_path, "react", {"build": "vite build"})

    assert FrameworkRunner.get_run_commands(project) == []

    with pytest.raises(RuntimeError):
        FrameworkRunner.run(project)


def test_project_without_package_json_never_gets_npm_commands(tmp_path):
    project = ProjectInfo(framework="react", root=str(tmp_path))

    assert FrameworkRunner.get_run_commands(project) == []
    assert FrameworkRunner.get_test_commands(project) == []


def test_test_command_requires_a_declared_test_script(tmp_path):
    without = npm_project(
        tmp_path, "react", {"dev": "vite", "build": "vite build"}
    )
    assert FrameworkRunner.get_test_commands(without) == []

    with_tests = npm_project(
        tmp_path, "react", {"dev": "vite", "test": "vitest run"}
    )
    assert FrameworkRunner.get_test_commands(with_tests) == [
        ["npm", "test"]
    ]


def test_python_frameworks_keep_their_commands():
    assert FrameworkRunner.get_run_commands(
        ProjectInfo(framework="django")
    ) == [["python", "manage.py", "runserver"]]
    assert FrameworkRunner.get_test_commands(
        ProjectInfo(framework="django")
    ) == [["python", "manage.py", "test"]]
    assert FrameworkRunner.get_test_commands(
        ProjectInfo(framework="fastapi")
    ) == [["pytest"]]


def test_unreadable_package_json_invents_nothing(tmp_path):
    (tmp_path / "package.json").write_text("{not json", encoding="utf-8")
    project = ProjectInfo(framework="react", root=str(tmp_path))

    assert FrameworkRunner.get_run_commands(project) == []
    assert FrameworkRunner.get_test_commands(project) == []


def test_build_command_requires_a_declared_build_script(tmp_path):
    without = npm_project(tmp_path, "vite", {"dev": "vite"})
    assert FrameworkRunner.get_build_commands(without) == []

    with_build = npm_project(
        tmp_path, "vite", {"dev": "vite", "build": "vite build"}
    )
    assert FrameworkRunner.get_build_commands(with_build) == [
        ["npm", "run", "build"]
    ]


def test_detected_project_reports_only_declared_commands(tmp_path):
    """FrameworkDetector fed the Project Card its npm commands."""

    from services.framework_detector import FrameworkDetector

    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {
                    "dev": "vite",
                    "build": "vite build",
                },
                "dependencies": {"react": "^18.2.0"},
                "devDependencies": {"vite": "^5.0.0"},
            }
        ),
        encoding="utf-8",
    )

    info = FrameworkDetector.detect(tmp_path)

    assert info.framework == "vite"
    assert info.run_command == ["npm", "run", "dev"]
    assert info.build_command == ["npm", "run", "build"]
    assert info.test_command == []

    card = _build_project_result(
        _card_state_with_project(info)
    )

    assert "npm start" not in " ".join(card["run_commands"])
    assert "npm test" not in " ".join(card["run_commands"])
    assert "npm run dev" in card["run_commands"]


def _card_state_with_project(info):
    state = finished_state(
        review_decision="clean",
        review_sequence=9,
        step_sequence=9,
    )
    state.project_info = info
    state.project_context = None
    return state


# =========================================================================
# 6. Tester must not claim a suite it never exercised
# =========================================================================


def test_runner_that_ran_zero_tests_reports_tests_unavailable(tmp_path):
    npm_project(tmp_path, "react", {"dev": "vite", "test": "vitest run"})

    state = AgentState(user_request="Build it.")
    state.workspace = str(tmp_path)
    state.metadata = {"workspace": str(tmp_path)}
    state.project_info = ProjectInfo(
        framework="react", root=str(tmp_path)
    )

    empty_run = ExecutionReport(
        success=True, exit_code=0, stdout="", stderr=""
    )

    with patch(
        "services.test_runner.CommandRunner.run",
        return_value=empty_run,
    ):
        result = TesterAgent(MagicMock()).execute(state)

    assert result.test_report["passed"] is False
    assert result.test_report["tests_run"] == 0
    assert result.test_report["tests_available"] is False
    assert _build_project_result(result)["tests_available"] is False


def test_react_project_without_a_test_script_never_runs_npm_test(tmp_path):
    """`npm error Missing script: "test"` must not be produced."""

    npm_project(
        tmp_path,
        "react",
        {"dev": "vite", "build": "vite build"},
    )
    (tmp_path / "src").mkdir()

    state = AgentState(user_request="Build it.")
    state.workspace = str(tmp_path)
    state.metadata = {"workspace": str(tmp_path)}
    state.project_info = ProjectInfo(
        framework="react", root=str(tmp_path)
    )

    services = MagicMock()

    with patch(
        "services.test_runner.CommandRunner.run"
    ) as runner:
        result = TesterAgent(services).execute(state)

    runner.assert_not_called()
    assert result.test_report["tests_available"] is False
    assert result.test_report["passed"] is False
    assert "test" in result.test_report["reason"]