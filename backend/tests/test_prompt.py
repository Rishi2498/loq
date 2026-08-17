from services.prompt_service import PromptService

service = PromptService()

planner = service.load("planner.md")

print(planner)