# class DummyTask:
#     agent = "Coder"
#     required_files = [
#         "workspace/plans/20260724_120544.json",
#         "rishikesh/store/models.py",
#         "rishikesh/store/views.py",
#     ]

# task = DummyTask()

# generated_files = {}

# for file_path in task.required_files:

#     if file_path.endswith(".json"):
#         print(f"Skipping: {file_path}")
#         continue

#     print(f"Generating: {file_path}")
#     generated_files[file_path] = "dummy code"

# print("\nGenerated Files:")
# print(generated_files)
# # import asyncio
# # import edge_tts

# # async def main():

# #     communicate = edge_tts.Communicate(
# #         "Data structures are like the blueprints for organizing and storing data in a way that makes it easy to access and manipulate. Think of them as tools that help you manage information efficiently, depending on what you need to do with it. Here a quick breakdown of common ones",
# #         "en-US-ChristopherNeural"
# #     )

# #     await communicate.save("test.mp3")

# # asyncio.run(main())

# # print("Done")
# # from config.settings import settings

# # print("Host:", settings.OLLAMA_HOST)
# # print("Planner:", settings.PLANNER_MODEL)
# # print("Coder:", settings.CODER_MODEL)
# # print("Streaming:", settings.STREAMING)
# # print("Retries:", settings.MAX_RETRIES)
# # from services.prompt_service import PromptService

# # service = PromptService()

# # print(service.planner(
# #     task="Build authentication",
# #     project="LoqAI"
# # ))
from routing.intents import Intent
from routing.intent_classifier import IntentClassifier
from routing.fast_intent_classifier import FastIntentClassifier


def test_chat():

    assert (
        IntentClassifier.classify(
            "hey hi tell me about u"
        )
        == Intent.CHAT
    )


def test_coding():

    assert (
        IntentClassifier.classify(
            "build a React dashboard"
        )
        == Intent.CODING
    )


def test_debugging():

    assert (
        IntentClassifier.classify(
            "fix this FastAPI error"
        )
        == Intent.REVIEW
    )


def test_architecture():

    assert (
        IntentClassifier.classify(
            "design the architecture"
        )
        == Intent.ARCHITECTURE
    )


def test_fast_classifier_chat():

    classifier = FastIntentClassifier()

    assert (
        classifier.classify(
            "hey hi tell me about u"
        )
        == Intent.CHAT
    )