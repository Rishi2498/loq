from services.prompt_service import PromptService
from services.llm_service import LLMService


def test_planner_llm():
    # Initialize services
    prompt_service = PromptService()
    llm = LLMService()

    # Load the planner system prompt
    system_prompt = prompt_service.planner()

    # Example user request
    user_prompt = """
Build a Django + React ride-sharing application with JWT authentication,
ride booking, payment integration, notifications, and an admin dashboard.
"""

    # Call the planner model
    response = llm.planner(
        system_prompt=system_prompt,
        user_prompt=user_prompt
    )

    print(response)
    assert response
