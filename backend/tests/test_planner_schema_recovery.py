"""
Regression: the exact malformed ExecutionPlan shapes observed from the
live Planner must not crash planning, and an unusable plan must fail
loudly instead of entering a pointless Fixer loop.

Reproduces the real failure recorded in
workspace/20261002_110122/.loq/project_state.json:

    request_type       = {"type": "internal_request"}     # dict, not str
    estimated_duration = {"hours": 4}                     # dict, not str
    missing_information= {"notes": ["..."]}               # dict, not list
    assumptions        = {"data": "..."}                  # dict, not list
    risks              = {"issues": ["..."]}              # dict, not list
    phases[0]          = {"task_id": "phase_1", ...}      # no phase/name/tasks
"""
import copy
import json
from unittest.mock import MagicMock

import pytest

from agents.planner_agent import PlannerAgent
from collaboration.workflow_router import WorkflowRouter
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan
from services.service_container import ServiceContainer

BASE_TASK = {
    "id": "task_1",
    "title": "Define requirements",
    "description": "Define specs",
    "objective": "Specs",
    "agent": "Planner",
    "action": "execute",
    "priority": "High",
    "complexity": "Medium",
    "estimated_duration": "15m",
    "depends_on": [],
    "required_context": [],
    "required_files": [],
    "required_tools": [],
    "validation": "v",
    "expected_output": "specs",
    "failure_recovery": "retry",
    "success_criteria": "done",
}

BASE_PLAN = {
    "request_type": "create_project",
    "summary": "Create calculator",
    "goal": "Calculator app",
    "overall_complexity": "medium",
    "estimated_duration": "2 hours",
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
            "tasks": [copy.deepcopy(BASE_TASK)],
        }
    ],
}


# --------------------------------------------------------------------
# The verbatim malformed payload captured from the failed live run.
# --------------------------------------------------------------------

REAL_MALFORMED_PLAN = {
    "request_type": {"type": "internal_request"},
    "summary": "Create a Python project with main.py",
    "goal": "Produce a runnable script and docs",
    "overall_complexity": "Low",
    "estimated_duration": {"hours": 4},
    "requires_memory": True,
    "requires_browser": False,
    "requires_repository_scan": True,
    "requires_existing_code": False,
    "missing_information": {"notes": "No specific details provided"},
    "assumptions": {"data": "Generic structure is acceptable"},
    "risks": {"issues": ["Incomplete details", "Schema misalignment"]},
    "phases": [
        {
            "task_id": "phase_1",
            "description": "Set up the project",
            "depends_on": [],
            "sub_tasks": [],
        }
    ],
}


@pytest.fixture
def services():
    container = ServiceContainer()
    container.llm = MagicMock()
    container.vector_memory = MagicMock()
    container.vector_memory.search_text.return_value = ""
    container.vector_memory.remember_execution_plan.return_value = None
    container.memory_retriever = MagicMock()
    container.memory_retriever.build_memory_package.return_value = {
        "query": "test",
        "repository_summary": "",
        "relevant_files": [],
        "relevant_chunks": [],
        "statistics": {"files": 0, "chunks": 0},
    }
    container.repository_context = MagicMock()
    container.repository_context.build_for_agent.return_value = "# Planner Context"
    return container


def make_state():
    state = AgentState()
    state.user_request = "Create a calculator"
    state.status = "initialized"
    state.metadata = {"workspace": "workspace/test"}
    return state


# --------------------------------------------------------------------
# 1. The exact malformed shape is normalized, not rejected.
# --------------------------------------------------------------------

def test_real_malformed_plan_scalars_and_lists_are_normalized(services):
    """The captured drift is repaired exactly, with nothing invented."""
    agent = PlannerAgent(services)

    normalized = agent._normalize_plan_dict(
        copy.deepcopy(REAL_MALFORMED_PLAN)
    )

    # request_type: {"type": "internal_request"} -> "internal_request"
    assert normalized["request_type"] == "internal_request"

    # estimated_duration: {"hours": 4} -> "4 hours"
    assert normalized["estimated_duration"] == "4 hours"

    # dict-wrapped lists become real string lists
    assert normalized["missing_information"] == [
        "No specific details provided"
    ]
    assert normalized["assumptions"] == [
        "Generic structure is acceptable"
    ]
    assert normalized["risks"] == [
        "Incomplete details",
        "Schema misalignment",
    ]

    # The phase ordinal is structural and recoverable from position.
    assert normalized["phases"][0]["phase"] == 1

    # "sub_tasks" is re-keyed to "tasks", preserving the exact objects.
    assert normalized["phases"][0]["tasks"] == []

    # But a missing phase NAME is never invented, so this payload is
    # still correctly rejected by Pydantic below.
    assert "name" not in normalized["phases"][0]


def test_real_malformed_plan_without_phase_name_is_rejected(services):
    """
    The captured payload has no phase name and no real tasks, so it is
    NOT recoverable. It must fail loudly instead of being repaired by
    inventing plan content.
    """
    agent = PlannerAgent(services)

    with pytest.raises(Exception) as excinfo:
        agent._validate_plan_payload(json.dumps(REAL_MALFORMED_PLAN))

    message = str(excinfo.value)
    assert "phases.0.name" in message
    assert "Input should be a valid string" not in message
    assert "Input should be a valid list" not in message


def test_real_malformed_plan_with_real_phase_body_is_accepted(services):
    """
    Same drift, but the phase actually carries a name and tasks.
    This is the recoverable case and it must reach a completed plan.
    """
    recoverable = copy.deepcopy(REAL_MALFORMED_PLAN)
    recoverable["phases"][0]["name"] = "Project Setup"
    recoverable["phases"][0]["sub_tasks"] = [copy.deepcopy(BASE_TASK)]

    services.llm.planner.return_value = json.dumps(recoverable)

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert services.llm.planner.call_count == 1
    assert updated.metadata["planner"]["schema_correction"] is False

    plan = updated.execution_plan
    assert plan.request_type == "internal_request"
    assert plan.estimated_duration == "4 hours"
    assert plan.missing_information == ["No specific details provided"]
    assert plan.risks == [
        "Incomplete details",
        "Schema misalignment",
    ]
    # The deterministic safety net prepends a Workspace discovery
    # phase, so locate the original phase by name rather than index.
    original = next(
        ph for ph in plan.phases if ph.name == "Project Setup"
    )
    assert original.tasks[0].id == "task_1"
    assert original.tasks[0].agent == "Planner"


def test_real_malformed_request_type_and_duration_reach_full_execute(services):
    """The bounded correction path recovers the captured drift."""
    unrecoverable = copy.deepcopy(REAL_MALFORMED_PLAN)
    recovered = copy.deepcopy(REAL_MALFORMED_PLAN)
    recovered["phases"][0]["name"] = "Project Setup"
    recovered["phases"][0]["sub_tasks"] = [copy.deepcopy(BASE_TASK)]

    services.llm.planner.side_effect = [
        json.dumps(unrecoverable),
        json.dumps(recovered),
    ]

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert updated.metadata["planner"]["schema_correction"] is True
    assert updated.execution_plan.request_type == "internal_request"
    assert updated.execution_plan.estimated_duration == "4 hours"


# --------------------------------------------------------------------
# 2. Missing phase ordinal is structural and recoverable.
# --------------------------------------------------------------------

def test_missing_phase_ordinal_is_derived_from_position(services):
    plan = copy.deepcopy(BASE_PLAN)
    del plan["phases"][0]["phase"]
    plan["phases"][0]["sub_tasks"] = [copy.deepcopy(BASE_TASK)]

    agent = PlannerAgent(services)
    parsed = agent._validate_plan_payload(json.dumps(plan))

    assert parsed.phases[0].phase == 1
    assert parsed.phases[0].name == "Planning"
    assert parsed.phases[0].tasks[0].id == "task_1"


def test_string_phase_ordinal_is_coerced(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["phase"] = "1"

    parsed = PlannerAgent(services)._validate_plan_payload(
        json.dumps(plan)
    )

    assert parsed.phases[0].phase == 1


# --------------------------------------------------------------------
# 3. A valid plan still parses on the first attempt.
# --------------------------------------------------------------------

def test_valid_plan_parses_without_correction(services):
    services.llm.planner.return_value = json.dumps(BASE_PLAN)

    updated = PlannerAgent(services).execute(make_state())

    assert updated.status == "planning_completed"
    assert services.llm.planner.call_count == 1
    assert updated.metadata["planner"]["schema_correction"] is False


# --------------------------------------------------------------------
# 4. Normalization must NOT invent or silently discard content.
# --------------------------------------------------------------------

def test_normalizer_does_not_invent_missing_phase_name_or_tasks(services):
    plan = copy.deepcopy(BASE_PLAN)
    del plan["phases"][0]["name"]
    del plan["phases"][0]["tasks"]

    with pytest.raises(Exception) as excinfo:
        PlannerAgent(services)._validate_plan_payload(json.dumps(plan))

    message = str(excinfo.value)
    assert "name" in message
    assert "tasks" in message


def test_normalizer_preserves_task_agents_and_ids(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["tasks"].append(
        dict(
            copy.deepcopy(BASE_TASK),
            id="task_2",
            agent="Coder",
            depends_on=["task_1"],
            required_files=["main.py"],
        )
    )

    parsed = PlannerAgent(services)._validate_plan_payload(
        json.dumps(plan)
    )

    agents = {
        t.id: t.agent for ph in parsed.phases for t in ph.tasks
    }
    assert agents == {"task_1": "Planner", "task_2": "Coder"}
    assert parsed.phases[0].tasks[1].required_files == ["main.py"]


def test_normalizer_does_not_weaken_unknown_dependency_validation(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["tasks"][0]["depends_on"] = ["task_9"]

    with pytest.raises(ValueError, match="Unknown dependency task_9"):
        PlannerAgent(services)._validate_plan_payload(json.dumps(plan))


def test_normalizer_does_not_weaken_duplicate_task_id_validation(services):
    plan = copy.deepcopy(BASE_PLAN)
    plan["phases"][0]["tasks"].append(copy.deepcopy(BASE_TASK))

    with pytest.raises(ValueError, match="Duplicate task id"):
        PlannerAgent(services)._validate_plan_payload(json.dumps(plan))


# --------------------------------------------------------------------
# 5. An unusable plan fails with the actionable planning error.
# --------------------------------------------------------------------

def test_unusable_plan_fails_with_actionable_error_and_no_files(services):
    """A plan with no recoverable structure must not reach the Fixer."""
    unusable = {
        "request_type": {"nested": {"deeply": "wrong"}},
        "phases": "not-a-list",
    }
    services.llm.planner.side_effect = [
        json.dumps(unusable),
        json.dumps(unusable),
    ]

    state = make_state()

    with pytest.raises(ValueError) as excinfo:
        PlannerAgent(services).execute(state)

    message = str(excinfo.value)
    assert "schema-correction attempt" in message
    assert "request_type" in message

    # No plan was manufactured, and nothing was generated.
    assert state.execution_plan is None
    assert state.generated_files == []


def test_invalid_plan_does_not_invoke_file_repair(services):
    """Regression for 'Fixer has no affected files to repair.' loop."""
    unusable = {
        "request_type": {"nested": {"deeply": "wrong"}},
        "phases": "not-a-list",
    }
    services.llm.planner.side_effect = [
        json.dumps(unusable),
        json.dumps(unusable),
    ]

    state = make_state()

    with pytest.raises(ValueError):
        PlannerAgent(services).execute(state)

    # Planner never called anything that writes files.
    services.llm.coder.assert_not_called()
    services.llm.fixer.assert_not_called()
    services.llm.executor.assert_not_called()


# --------------------------------------------------------------------
# 6. Schema-constrained decoding is actually requested.
# --------------------------------------------------------------------

def test_planner_requests_execution_plan_schema_constraint(services):
    services.llm.planner.return_value = json.dumps(BASE_PLAN)

    PlannerAgent(services).execute(make_state())

    schema = services.llm.planner.call_args_list[0][1]["json_schema"]
    for key in (
        "request_type", "summary", "goal", "overall_complexity",
        "estimated_duration", "requires_memory", "requires_browser",
        "requires_repository_scan", "requires_existing_code",
        "missing_information", "assumptions", "risks", "phases",
    ):
        assert key in schema["required"]
        assert key in schema["properties"]
    assert schema == ExecutionPlan.model_json_schema()


def test_schema_correction_also_uses_schema_constraint(services):
    services.llm.planner.side_effect = [
        json.dumps({"not": "a plan"}),
        json.dumps(BASE_PLAN),
    ]

    PlannerAgent(services).execute(make_state())

    assert services.llm.planner.call_count == 2
    for call in services.llm.planner.call_args_list:
        assert (
            call[1]["json_schema"]
            == ExecutionPlan.model_json_schema()
        )


# --------------------------------------------------------------------
# 7. Router must terminate instead of looping into the Fixer.
# --------------------------------------------------------------------

def test_router_terminates_when_no_files_were_generated():
    state = AgentState()
    state.status = "execution_failed"
    state.execution_plan = None
    state.metadata = {
        "recovery_agent": "Fixer",
        "last_error": "Planner output failed ExecutionPlan validation",
    }
    state.generated_files = []

    assert WorkflowRouter().next_agent(state) is None


def test_router_still_repairs_when_files_exist():
    state = AgentState()
    state.status = "execution_failed"
    state.execution_plan = None
    state.metadata = {"recovery_agent": "Fixer"}
    state.generated_files = ["main.py"]

    assert WorkflowRouter().next_agent(state) == "Fixer"


def test_router_still_runs_reviewer_when_files_exist():
    state = AgentState()
    state.status = "execution_failed"
    state.execution_plan = None
    state.metadata = {"recovery_agent": "Reviewer"}
    state.generated_files = ["main.py"]

    assert WorkflowRouter().next_agent(state) == "Reviewer"


def test_router_still_runs_reviewer_without_files():
    """
    The Reviewer must still be able to diagnose a Planner failure.
    Only the Fixer is blocked, because only the Fixer needs files.
    """
    state = AgentState()
    state.status = "execution_failed"
    state.execution_plan = None
    state.metadata = {
        "recovery_agent": "Reviewer",
        "last_error": "Planner output failed ExecutionPlan validation",
    }
    state.generated_files = []

    assert WorkflowRouter().next_agent(state) == "Reviewer"


def test_router_blocks_fixer_loop_after_planner_failure():
    """
    End-to-end shape of the real failure: Planner fails, Reviewer
    diagnoses and hands off to the Fixer, but nothing was generated.
    The Fixer must NOT run, or it loops forever with
    'Fixer has no affected files to repair.'
    """
    state = AgentState()
    state.status = "execution_failed"
    state.execution_plan = None
    state.metadata = {
        "recovery_agent": "Fixer",
        "needs_fix": True,
        "last_error": "Planner output failed ExecutionPlan validation",
    }
    state.generated_files = []

    assert WorkflowRouter().next_agent(state) is None