from collaboration.agent_pipeline import AgentPipeline
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan, Phase
from models.task import Task


def make_plan():
    agents = ["Workspace", "Planner", "Coder", "Validator", "Tester", "Executor", "Reviewer"]
    tasks = []
    for i, ag in enumerate(agents):
        tasks.append(
            Task(
                id=f"t{i}",
                title=f"{ag} work",
                description="d",
                objective="o",
                agent=ag,
                priority="High",
                complexity="Medium",
                estimated_duration="5m",
                depends_on=[f"t{i-1}"] if i else [],
                required_context=[],
                required_files=["main.py"] if ag == "Coder" else [],
                required_tools=[],
                validation="v",
                expected_output="e",
                failure_recovery="f",
                success_criteria="s",
            )
        )
    return ExecutionPlan(
        request_type="create_project",
        summary="s",
        goal="g",
        overall_complexity="m",
        estimated_duration="1h",
        requires_memory=True,
        requires_browser=False,
        requires_repository_scan=True,
        requires_existing_code=False,
        missing_information=[],
        assumptions=[],
        risks=[],
        phases=[Phase(phase=1, name="P", tasks=tasks)],
    )


def test_implementation_dag_agents_resolve():
    pipeline = AgentPipeline()
    plan = make_plan()
    agents = [t.agent for ph in plan.phases for t in ph.tasks]
    assert agents == ["Workspace", "Planner", "Coder", "Validator", "Tester", "Executor", "Reviewer"]
    for task_agent in agents:
        assert pipeline.contains(task_agent), f"{task_agent} not registered"
        assert pipeline.get(task_agent) is not None


def test_no_duplicate_registration():
    import pytest

    pipeline = AgentPipeline()
    from agents.coder_agent import CoderAgent

    with pytest.raises(ValueError):
        pipeline.register(CoderAgent(pipeline.services))
