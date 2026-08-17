from routing.intents import Intent
from routing.intent_classifier import IntentClassifier

from collaboration.collaboration_engine import CollaborationEngine
from services.service_container import get_services
from config.settings import settings


class IntentRouter:

    def __init__(self):
        self.classifier = IntentClassifier()
        self.services = get_services()
        self.engine = CollaborationEngine()

    # =====================================================
    # CLASSIFICATION
    # =====================================================

    def classify(self, user_request: str) -> Intent:

        intent = self.classifier.classify(
            user_request
        )

        print(
            f"[ROUTER] Intent: {intent.value}"
        )

        return intent

    # =====================================================
    # CHAT
    # =====================================================

    def chat(self, user_request: str):

        print("[ROUTER] → CHAT")

        response = self.services.llm.generate(
            model=settings.PLANNER_MODEL,

            system_prompt="""
You are LoqAI.

You are currently handling a normal conversation.

Respond naturally and helpfully.

Do NOT:
- create a coding plan
- create coding tasks
- invoke the Planner
- invoke the Coder
- invoke the collaboration engine
- execute tools
""",

            user_prompt=user_request,
        )

        return {
            "success": True,
            "intent": Intent.CHAT.value,
            "message": response,
            "workspace": "",
        }

    # =====================================================
    # VOICE
    # =====================================================

    def voice(self, user_request: str):

        print("[ROUTER] → VOICE")

        response = self.services.llm.generate(
            model=settings.PLANNER_MODEL,

            system_prompt="""
You are LoqAI Voice Assistant.

Respond naturally and concisely.

Do not invoke the coding workflow.
""",

            user_prompt=user_request,
        )

        return {
            "success": True,
            "intent": Intent.VOICE.value,
            "message": response,
            "workspace": "",
        }

    # =====================================================
    # ENGINEERING WORKFLOW
    # =====================================================

    def engineering(self, state):

        print(
            "[ROUTER] → COLLABORATION ENGINE"
        )

        return self.engine.stream(state)

    # =====================================================
    # EXECUTE
    # =====================================================

    def execute(self, state):

        intent = self.classify(
            state.user_request
        )

        # -----------------------------
        # Conversation
        # -----------------------------

        if intent == Intent.CHAT:

            return self.chat(
                state.user_request
            )

        # -----------------------------
        # Voice
        # -----------------------------

        if intent == Intent.VOICE:

            return self.voice(
                state.user_request
            )

        # -----------------------------
        # Engineering
        # -----------------------------

        if intent in {
            Intent.CODING,
            Intent.REVIEW,
            Intent.ARCHITECTURE,
            Intent.EXECUTION,
            Intent.DOCUMENTATION,
            Intent.REPOSITORY,
        }:

            return self.engineering(state)

        # -----------------------------
        # Unknown
        # -----------------------------

        return self.chat(
            state.user_request
        )

    # =====================================================
    # STREAM
    # =====================================================

    def stream(self, state):

        intent = self.classify(
            state.user_request
        )

        # -----------------------------
        # Chat
        # -----------------------------

        if intent == Intent.CHAT:

            return self.services.llm.generate(
                model=settings.PLANNER_MODEL,

                system_prompt="""
You are LoqAI.

Respond naturally.

Do not create execution plans.
Do not invoke coding agents.
Do not execute tools.
""",

                user_prompt=state.user_request,
                stream=True,
            )

        # -----------------------------
        # Voice
        # -----------------------------

        if intent == Intent.VOICE:

            return self.services.llm.generate(
                model=settings.PLANNER_MODEL,

                system_prompt="""
You are LoqAI Voice Assistant.

Respond naturally and concisely.
""",

                user_prompt=state.user_request,
                stream=True,
            )

        # -----------------------------
        # Engineering
        # -----------------------------

        if intent in {
            Intent.CODING,
            Intent.REVIEW,
            Intent.ARCHITECTURE,
            Intent.EXECUTION,
            Intent.DOCUMENTATION,
            Intent.REPOSITORY,
        }:

            return self.engine.stream(state)

        # -----------------------------
        # Fallback
        # -----------------------------

        return self.services.llm.generate(
            model=settings.PLANNER_MODEL,

            system_prompt="""
You are LoqAI.

Answer naturally.
Do not execute coding workflows.
""",

            user_prompt=state.user_request,
            stream=True,
        )