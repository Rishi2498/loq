import ollama

from config.settings import settings


def test_ollama_connection():

    client = ollama.Client(
        host=settings.OLLAMA_HOST
    )

    response = client.chat(
        model=settings.PLANNER_MODEL,
        messages=[
            {
                "role": "user",
                "content": "Reply with exactly: OK"
            }
        ],
    )

    content = response["message"]["content"]

    assert content
    print("\nOllama response:", content)
# from services.llm_service import LLMService

# llm = LLMService()

# system_prompt = """
# You are an expert computer science teacher.

# Explain concepts simply.
# """

# user_prompt = """
# Explain binary search in one paragraph.
# """

# response = llm.planner(
#     system_prompt=system_prompt,
#     user_prompt=user_prompt
# )

# print(str(response))