from models.agent_state import AgentState
from collaboration.workflow_router import WorkflowRouter


def make_state(status):
    state = AgentState()
    state.status = status
    return state


def test_initial_routes_to_planner():

    router = WorkflowRouter()

    state = make_state("initialized")

    assert router.next_agent(state) == "Planner"


def test_planning_routes_to_coder():

    router = WorkflowRouter()

    state = make_state(
        "planning_completed"
    )

    assert router.next_agent(state) == "Coder"


def test_coding_routes_to_executor():

    router = WorkflowRouter()

    state = make_state(
        "coding_completed"
    )

    assert router.next_agent(state) == "Executor"


def test_execution_success_ends_workflow():

    router = WorkflowRouter()

    state = make_state(
        "execution_completed"
    )

    assert router.next_agent(state) is None


def test_execution_failure_routes_to_reviewer():

    router = WorkflowRouter()

    state = make_state(
        "execution_failed"
    )

    assert router.next_agent(state) == "Reviewer"


def test_review_routes_to_fixer():

    router = WorkflowRouter()

    state = make_state(
        "fix_required"
    )

    assert router.next_agent(state) == "Fixer"


def test_review_completed_ends_workflow():

    router = WorkflowRouter()

    state = make_state(
        "review_completed"
    )

    assert router.next_agent(state) is None


def test_fix_routes_to_executor():

    router = WorkflowRouter()

    state = make_state(
        "fixing_completed"
    )

    assert router.next_agent(state) == "Executor"