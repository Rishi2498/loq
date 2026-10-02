"""Regression: executor success only completes the workflow once review is done.

Guards the real end-to-end path where `execution_completed` (the Executor ran the
project successfully) must NOT terminate the workflow while a Reviewer task is
still pending, and must still be promoted to `workflow_completed` and persisted
to project_state.json when no work remains.
"""

import json
import tempfile
from pathlib import Path

from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.state_manager import StateManager
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase
from models.task import Task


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


def make_plan(extra_pending_task=True):
    tasks = [make_task("task_x", "Executor")]
    if extra_pending_task:
        # A Reviewer task that must actually run before the workflow can
        # be considered complete.
        tasks.append(make_task("task_z", "Reviewer"))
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


class FakeAgent:
    def __init__(self, name, fn):
        self.name = name
        self._fn = fn
        self.calls = 0

    def execute(self, state):
        self.calls += 1
        return self._fn(state)


def ok_executor(state):
    state.status = "execution_completed"
    state.execution_success = True
    return state


def ok_reviewer(state):
    state.status = "workflow_completed"
    state.execution_success = True
    return state


def make_state(workspace=None, status="initialized", extra_pending_task=True):
    state = AgentState()
    state.user_request = "Build it."
    state.status = status
    state.metadata = {}
    state.execution_plan = make_plan(extra_pending_task=extra_pending_task)
    state.workspace = workspace or ""
    if workspace:
        state.metadata["workspace"] = workspace
    return state


def make_controller(fakes):
    pipeline = AgentPipeline.__new__(AgentPipeline)
    pipeline._agents = {}
    pipeline._order = []
    pipeline.services = None
    for fake in fakes:
        pipeline.register(fake)
    controller = ExecutionController(
        pipeline=pipeline,
        router=WorkflowRouter(),
        state_manager=StateManager(),
    )
    controller.max_iterations = 10
    controller.max_fix_loops = 2
    return controller


def test_executor_success_awaits_pending_reviewer():
    """
    A successful build must not skip review.

    The real end-to-end run completed the Executor and returned a
    Project Card without ever running the Reviewer.
    """
    with tempfile.TemporaryDirectory() as td:
        ws = str(Path(td) / "myproj")
        Path(ws).mkdir(parents=True)

        executor = FakeAgent("Executor", ok_executor)
        reviewer = FakeAgent("Reviewer", ok_reviewer)
        controller = make_controller([executor, reviewer])

        result = controller.execute(
            make_state(workspace=ws, status="initialized")
        )

        assert executor.calls == 1
        assert reviewer.calls == 1, (
            "the Reviewer never ran for a successful implementation"
        )
        assert result.execution_success is True


def test_executor_success_promoted_and_persisted():
    """
    With no outstanding work, executor success still completes the
    workflow and is persisted to disk.
    """
    with tempfile.TemporaryDirectory() as td:
        ws = str(Path(td) / "myproj")
        Path(ws).mkdir(parents=True)
        controller = make_controller([FakeAgent("Executor", ok_executor)])
        result = controller.execute(
            make_state(
                workspace=ws,
                status="initialized",
                extra_pending_task=False,
            )
        )

        assert result.status == "workflow_completed"
        assert result.execution_success is True

        state_file = Path(ws) / ".loq" / "project_state.json"
        assert state_file.exists()
        persisted = json.loads(state_file.read_text(encoding="utf-8"))
        assert persisted.get("status") == "workflow_completed"


def test_executor_success_promoted_without_workspace():
    controller = make_controller([FakeAgent("Executor", ok_executor)])
    result = controller.execute(
        make_state(
            workspace="",
            status="initialized",
            extra_pending_task=False,
        )
    )
    assert result.status == "workflow_completed"
    assert result.execution_success is True


def test_executor_failure_not_promoted():
    def failing_executor(state):
        state.status = "execution_failed"
        state.execution_success = False
        return state

    with tempfile.TemporaryDirectory() as td:
        ws = str(Path(td) / "proj")
        Path(ws).mkdir(parents=True)
        controller = make_controller([FakeAgent("Executor", failing_executor)])
        result = controller.execute(
            make_state(workspace=ws, status="initialized")
        )
        assert result.status != "workflow_completed"
        state_file = Path(ws) / ".loq" / "project_state.json"
        if state_file.exists():
            persisted = json.loads(
                state_file.read_text(encoding="utf-8")
            )
            assert persisted.get("status") != "workflow_completed"