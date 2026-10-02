from services.prompt_service import PromptService


def test_prompt_loads_planner():
    service = PromptService()

    planner = service.load("planner.md")

    print(planner)
    assert planner
