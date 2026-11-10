"""Assistant orchestration layer.

Routes a user request to either Personal Assistant Mode or Developer
Mode based on intent detection. Developer Mode uses the existing
CollaborationEngine unchanged; Personal Mode uses the central LLMService
with persistent conversation history.

The orchestrator is mode-agnostic: it never decides *what* to do beyond
intent routing. Sensitive/external operations (email, calendar, shell)
are handled by the typed tool registry with explicit approval.
"""

from __future__ import annotations

from typing import Optional

from assistant.intent_router import AssistantIntent, AssistantIntentRouter
from assistant.modes.developer_mode import DeveloperMode
from assistant.modes.personal_mode import PersonalMode


class AssistantOrchestrator:
    def __init__(self) -> None:
        self.router = AssistantIntentRouter()
        self._personal: Optional[PersonalMode] = None
        self._developer: Optional[DeveloperMode] = None

    @property
    def personal(self) -> PersonalMode:
        if self._personal is None:
            self._personal = PersonalMode()
        return self._personal

    @property
    def developer(self) -> DeveloperMode:
        if self._developer is None:
            self._developer = DeveloperMode()
        return self._developer

    def route(
        self,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        mode: Optional[str] = None,
        db=None,
    ) -> dict:
        """Route ``message`` to the appropriate mode and return a result.

        ``mode`` can force ``"developer"`` or ``"personal"``; otherwise
        intent detection decides.
        """
        if mode == "developer":
            intent = AssistantIntent.DEVELOPER
        elif mode == "personal":
            intent = AssistantIntent.PERSONAL_CHAT
        else:
            intent = self.router.classify(message)

        # Developer Mode: existing CollaborationEngine path.
        if intent == AssistantIntent.DEVELOPER:
            result = self.developer.handle(message)
            return {
                "message": result.get("message", ""),
                "session_id": session_id,
                "mode": "developer",
                "intent": "developer",
                "developer_result": result,
            }

        # Personal Assistant Mode: LLM conversation + session history.
        return self.personal.handle(user_id, message, session_id, db)
