from collaboration.agent_pipeline import AgentPipeline
from services.service_container import get_services


def test_pipeline_registers_agents():

    services = get_services()

    pipeline = AgentPipeline(
        services
    )

    names = pipeline.names()

    assert "Planner" in names
    assert "Coder" in names
    assert "Executor" in names
    assert "Reviewer" in names
    assert "Fixer" in names


def test_pipeline_has_no_duplicates():

    services = get_services()

    pipeline = AgentPipeline(
        services
    )

    names = pipeline.names()

    assert len(names) == len(set(names))


def test_pipeline_returns_agents():

    services = get_services()

    pipeline = AgentPipeline(
        services
    )

    assert pipeline.get("Planner") is not None
    assert pipeline.get("Coder") is not None
    assert pipeline.get("Executor") is not None