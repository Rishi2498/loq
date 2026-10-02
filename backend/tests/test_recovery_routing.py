"""Regression: explicit failure recovery beats pending-task priority.

Guards against the Tester <-> Executor livelock where rollback made a
pending Tester task starve Reviewer/Fixer forever.
"""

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


def make_plan():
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
        phases=[
            Phase(
                phase=1,
                name="Build",
                tasks=[
                    make_task("task_t", "Tester"),
                    make_task("task_x", "Executor", depends_on=["task_t"]),
                ],
            )
        ],
    )


class FakeAgent:
    def __init__(self, name, fn):
        self.name = name
        self._fn = fn
        self.calls = 0

    def execute(self, state):
        self.calls += 1
        return self._fn(state)


def make_state(plan=None, status="testing_completed"):
    state = AgentState()
    state.user_request = "Build it."
    state.status = status
    state.metadata = {}
    state.execution_plan = plan or make_plan()
    # These scenarios all start after the Coder stage, so a built
    # project exists on disk. The router only sends work to the Fixer
    # when there are generated files to repair.
    state.generated_files = ["main.py"]
    return state


def make_controller(fakes, max_iterations=20, max_fix_loops=5):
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
    controller.max_iterations = max_iterations
    controller.max_fix_loops = max_fix_loops
    return controller


def ok_tester(state):
    state.status = "testing_completed"
    return state


def ok_reviewer(state):
    state.status = "fix_required"
    state.metadata["needs_fix"] = True
    return state


def ok_reviewer_no_fix(state):
    state.status = "review_completed"
    return state


def ok_fixer(state):
    state.status = "fixing_completed"
    return state


def boom(state):
    raise RuntimeError("simulated executor failure")


# Test A: failure routes to recovery agent next.
def test_executor_failure_routes_to_reviewer_next():
    tester = FakeAgent("Tester", ok_tester)
    executor = FakeAgent("Executor", boom)
    reviewer = FakeAgent("Reviewer", ok_reviewer)
    fixer = FakeAgent("Fixer", ok_fixer)
    controller = make_controller([tester, executor, reviewer, fixer])

    state = make_state()
    # Tester task already done; Executor task next.
    for ph in state.execution_plan.phases:
        for t in ph.tasks:
            if t.id == "task_t":
                t.status = "completed"
    controller.state_manager.initialize(state)
    controller._execute_agent("Executor")

    live = controller.state_manager.state
    assert live.metadata.get("recovery_agent") == "Reviewer"
    assert WorkflowRouter().next_agent(live) == "Reviewer"


# Test B: pending Tester cannot override active recovery.
def test_pending_tester_cannot_override_recovery():
    state = make_state()
    state.metadata["recovery_agent"] = "Reviewer"

    assert WorkflowRouter().next_agent(state) == "Reviewer"


# Test C: after repair, the failed task is retried normally.
def test_failed_task_retried_after_repair():
    tester = FakeAgent("Tester", ok_tester)
    executor = FakeAgent("Executor", boom)
    reviewer = FakeAgent("Reviewer", ok_reviewer)
    fixer = FakeAgent("Fixer", ok_fixer)
    controller = make_controller([tester, executor, reviewer, fixer])

    state = make_state()
    for ph in state.execution_plan.phases:
        for t in ph.tasks:
            if t.id == "task_t":
                t.status = "completed"
    controller.state_manager.initialize(state)
    controller._execute_agent("Executor")  # fails -> recovery Reviewer
    live = controller.state_manager.state
    assert live.metadata.get("recovery_agent") == "Reviewer"
    controller._execute_agent("Reviewer")  # ok -> recovery Fixer
    live = controller.state_manager.state
    assert live.metadata.get("recovery_agent") == "Fixer"
    controller._execute_agent("Fixer")  # ok -> recovery cleared

    live = controller.state_manager.state
    assert live.metadata.get("recovery_agent") is None
    nxt = controller.scheduler.next_task(live)
    assert nxt is not None
    assert nxt.id == "task_x"
    assert nxt.agent == "Executor"


# Test D: no Tester <-> Executor livelock; loop terminates.
def test_no_tester_executor_livelock():
    calls = {"Tester": 0}

    def counting_tester(state):
        calls["Tester"] += 1
        return ok_tester(state)

    controller = make_controller(
        [
            FakeAgent("Tester", counting_tester),
            FakeAgent("Executor", boom),
            FakeAgent("Reviewer", ok_reviewer),
            FakeAgent("Fixer", ok_fixer),
        ],
        max_iterations=10,
        max_fix_loops=1,
    )
    result = controller.execute(make_state())

    history = [
        h["agent"] for h in result.metadata.get("workflow_history", [])
    ]
    # Recovery chain engaged (no Tester/Executor-only livelock).
    assert "Reviewer" in history
    assert "Fixer" in history
    # Terminated via retry budget, not the iteration cap.
    assert result.status == "workflow_failed"
    assert controller.state_manager.iteration < 10
    # Tester only re-runs to re-verify after repair, bounded by budget.
    assert calls["Tester"] <= 2


# Test E: successful DAG behavior unchanged.
def test_successful_dag_unchanged():
    def ok_executor(state):
        state.status = "execution_completed"
        return state

    controller = make_controller(
        [
            FakeAgent("Tester", ok_tester),
            FakeAgent("Executor", ok_executor),
        ]
    )
    result = controller.execute(make_state(status="initialized"))

    order = [
        h["agent"] for h in result.metadata.get("workflow_history", [])
    ]
    assert order == ["Tester", "Executor"]
    assert result.status == "workflow_completed"
    assert result.metadata.get("recovery_agent") is None
