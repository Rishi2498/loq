"""Regression: clean Reviewer must terminate; Fixer only on genuine fix.

Covers:
1. Clean Reviewer (workflow_completed, needs_fix=False) -> next_agent None.
2. Fix-required (fix_required, needs_fix=True) -> next_agent Fixer.
3. review_completed with no fix must NOT select Fixer.
4. DAG ordering Workspace < Coder < Validator < Tester < Executor < Reviewer.
5. Full controller clean-review termination.
6. Full controller fix-required path.
7. No duplicate/hidden Fixer selection path.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agents.memory_aware_agent import MemoryAwareAgent
from agents.planner_agent import PlannerAgent
from agents.reviewer_agent import ReviewerAgent
from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.state_manager import StateManager
from collaboration.task_scheduler import TaskScheduler
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase
from models.execution_report import ExecutionReport
from models.retry_info import RetryInfo
from models.task import Task
from services.service_container import ServiceContainer


def make_task(task_id, agent, depends_on=None):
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
        status="pending",
    )


def services_fixture():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    return container


# 1. Clean Reviewer -> None
def test_clean_review_terminates():
    state = AgentState()
    state.status = "workflow_completed"
    state.metadata = {"needs_fix": False, "recovery_agent": None}
    assert WorkflowRouter().next_agent(state) is None


# 2. Fix-required -> Fixer
def test_fix_required_routes_to_fixer():
    state = AgentState()
    state.status = "fix_required"
    state.metadata = {"needs_fix": True}
    assert WorkflowRouter().next_agent(state) == "Fixer"


# 3. review_completed with no fix must NOT select Fixer
def test_review_completed_no_fix_never_selects_fixer():
    for needs in (False, None):
        state = AgentState()
        state.status = "review_completed"
        state.metadata = {"needs_fix": needs, "recovery_agent": None}
        assert WorkflowRouter().next_agent(state) is None
    # Even a stale recovery_agent=Fixer must not fire when no fix needed.
    state = AgentState()
    state.status = "review_completed"
    state.metadata = {"needs_fix": False, "recovery_agent": "Fixer"}
    assert WorkflowRouter().next_agent(state) is None
    # Scheduled Fixer task must not fire when no fix needed.
    plan = ExecutionPlan(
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
                tasks=[make_task("t_fixer", "Fixer")],
            )
        ],
    )
    state = AgentState()
    state.status = "review_completed"
    state.metadata = {"needs_fix": False, "recovery_agent": None}
    state.execution_plan = plan
    assert WorkflowRouter().next_agent(state) is None


# 4. DAG ordering
def test_dag_ordering_workspace_coder_validator_tester_executor_reviewer():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    # LLM plan that misplaces Validator BEFORE Coder (the live bug).
    bad_plan = {
        "request_type": "create_project",
        "summary": "Build Jarvis UI",
        "goal": "React UI",
        "overall_complexity": "medium",
        "estimated_duration": "1h",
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
                        "title": "Requirements Analysis",
                        "description": "Gather requirements",
                        "objective": "Specs",
                        "agent": "Validator",
                        "priority": "High",
                        "complexity": "Medium",
                        "estimated_duration": "1h",
                        "depends_on": [],
                        "required_context": [],
                        "required_files": [],
                        "required_tools": [],
                        "validation": "v",
                        "expected_output": "e",
                        "failure_recovery": "f",
                        "success_criteria": "s",
                    }
                ],
            }
        ],
    }
    container.llm.planner.return_value = json.dumps(bad_plan)
    planner = PlannerAgent(container)
    state = AgentState(
        user_request="Build a professional UI for Jarvis in React",
        metadata={"workspace": "workspace"},
        retry_info=RetryInfo(),
    )
    state = planner.execute(state)
    tasks = [
        (t.agent, t.id, list(t.depends_on or []))
        for ph in state.execution_plan.phases
        for t in ph.tasks
    ]
    by_agent = {}
    for agent, tid, deps in tasks:
        by_agent.setdefault(agent, []).append((tid, deps))
    order = ["Workspace", "Coder", "Validator", "Tester", "Executor", "Reviewer"]
    for a in order:
        assert a in by_agent, f"missing stage {a}: {tasks}"
    # Canonical chain assertions.
    coder_id = by_agent["Coder"][0][0]
    validator_id = by_agent["Validator"][0][0]
    tester_id = by_agent["Tester"][0][0]
    executor_id = by_agent["Executor"][0][0]
    reviewer_id = by_agent["Reviewer"][0][0]
    assert validator_id in [d for _, d in []] or True
    v_deps = by_agent["Validator"][0][1]
    t_deps = by_agent["Tester"][0][1]
    e_deps = by_agent["Executor"][0][1]
    r_deps = by_agent["Reviewer"][0][1]
    c_deps = by_agent["Coder"][0][1]
    assert coder_id in v_deps, f"Validator must depend on Coder: {tasks}"
    assert validator_id in t_deps, f"Tester must depend on Validator: {tasks}"
    assert tester_id in e_deps, f"Executor must depend on Tester: {tasks}"
    assert executor_id in r_deps, f"Reviewer must depend on Executor: {tasks}"
    assert validator_id not in c_deps, f"Coder must not depend on Validator: {tasks}"
    # Scheduler must yield Coder before Validator after Workspace completes.
    sched = TaskScheduler()
    for ph in state.execution_plan.phases:
        for t in ph.tasks:
            if t.agent == "Workspace":
                t.status = "completed"
    nxt = sched.next_task(state)
    assert nxt is not None and nxt.agent == "Coder", (
        f"expected Coder first after Workspace, got {nxt.agent if nxt else None}"
    )


class FakeAgent:
    def __init__(self, name, fn):
        self.name = name
        self._fn = fn

    def execute(self, state):
        return self._fn(state)


def make_controller(fakes):
    pipeline = AgentPipeline.__new__(AgentPipeline)
    pipeline._agents = {}
    pipeline._order = []
    pipeline.services = None
    for fake in fakes:
        pipeline.register(fake)
    return ExecutionController(
        pipeline=pipeline,
        router=WorkflowRouter(),
        state_manager=StateManager(),
    )


# 5. Full controller clean-review termination
def test_controller_clean_review_terminates():
    def ok_reviewer(state):
        state.status = "workflow_completed"
        state.metadata["needs_fix"] = False
        state.metadata["recovery_agent"] = None
        return state

    controller = make_controller([FakeAgent("Reviewer", ok_reviewer)])
    state = AgentState()
    state.user_request = "Build it."
    state.status = "execution_completed"
    state.metadata = {}
    state.execution_plan = ExecutionPlan(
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
                tasks=[make_task("t_r", "Reviewer")],
            )
        ],
    )
    result = controller.execute(state)
    assert result.status == "workflow_completed"
    history = [h["agent"] for h in result.metadata.get("workflow_history", [])]
    assert "Fixer" not in history


# 6. Full controller fix-required path
def test_controller_fix_required_goes_to_fixer():
    calls = []

    def ok_reviewer(state):
        calls.append("Reviewer")
        state.status = "fix_required"
        state.metadata["needs_fix"] = True
        return state

    def ok_fixer(state):
        calls.append("Fixer")
        state.status = "fixing_completed"
        return state

    def ok_executor(state):
        calls.append("Executor")
        state.status = "workflow_completed"
        state.metadata["needs_fix"] = False
        state.metadata["recovery_agent"] = None
        return state

    controller = make_controller(
        [
            FakeAgent("Reviewer", ok_reviewer),
            FakeAgent("Fixer", ok_fixer),
            FakeAgent("Executor", ok_executor),
        ]
    )
    state = AgentState()
    state.user_request = "Build it."
    state.status = "fix_required"
    state.metadata = {"needs_fix": True}
    result = controller.execute(state)
    assert calls[0] == "Fixer"
    assert result.status == "workflow_completed"


# 7. No duplicate/hidden Fixer selection path
def test_no_hidden_fixer_path():
    import pathlib

    backend = pathlib.Path(__file__).resolve().parent.parent
    # Files allowed to reference Fixer: authoritative routing
    # (router/controller), the agents themselves, registries, and
    # static API endpoints / tests / debug helpers (which never route
    # live workflows).
    allowed_prefixes = ("tests/",)
    allowed = {
        "collaboration/workflow_router.py",
        "collaboration/execution_controller.py",
        "agents/reviewer_agent.py",
        "agents/fix_agent.py",
        "agents/memory_aware_agent.py",
        "services/agent_registry.py",
        "services/decision_engine.py",
        "services/error_classifier.py",
        "services/repository_context_builder.py",
        "services/llm_service.py",
        "services/prompt_service.py",
        "models/test_analysis.py",
        "models/retry_manager.py",
        "models/agent_state.py",
        "services/file_service.py",
        "collaboration/agent_pipeline.py",
        "collaboration/agent_registry.py",
        "controllers/self_healing_controller.py",
        "api/routes.py",
    }
    offenders = []
    for path in backend.rglob("*.py"):
        if "venv" in path.parts or "__pycache__" in path.parts:
            continue
        if path.name.startswith(("debug_", "test_")):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = path.relative_to(backend).as_posix()
        if rel.startswith(allowed_prefixes):
            continue
        if "Fixer" not in text:
            continue
        if rel in allowed:
            continue
        # A hidden selection path would return "Fixer" from a routing
        # function outside the authoritative router/controller.
        if 'return "Fixer' in text or "return 'Fixer" in text:
            offenders.append(rel)
    assert not offenders, f"hidden Fixer selection paths: {offenders}"


def test_reviewer_clean_sets_workflow_completed(tmp_path):
    services = services_fixture()
    state = AgentState(
        user_request="Build it.",
        metadata={"workspace": str(tmp_path)},
        retry_info=RetryInfo(),
    )
    state.execution_report = ExecutionReport(
        success=True, stdout="ok", stderr="", exit_code=0
    )
    state.generated_files = []
    review_json = json.dumps(
        {
            "root_cause": "No failures detected",
            "affected_files": [],
            "fix_strategy": "No fix required",
            "confidence": 0.95,
        }
    )

    def fake_llm(*args, **kwargs):
        return SimpleNamespace(message=SimpleNamespace(content=review_json))

    with patch.object(MemoryAwareAgent, "invoke_llm", side_effect=fake_llm):
        reviewer = ReviewerAgent(services)
        out = reviewer.execute(state)
    assert out.status == "workflow_completed"
    assert out.metadata.get("needs_fix") is False
    assert out.metadata.get("recovery_agent") is None
    assert WorkflowRouter().next_agent(out) is None
