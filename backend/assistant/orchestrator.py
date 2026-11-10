"""Assistant orchestration layer.

Routes a user request to either Personal Assistant Mode or Developer
Mode based on intent detection. Developer Mode uses the existing
CollaborationEngine unchanged; Personal Mode uses the central LLMService
with persistent conversation history and optional tool orchestration.

The orchestrator is mode-agnostic: it never decides *what* to do beyond
intent routing. Sensitive/external operations (email, calendar, shell)
are handled by the typed tool registry with explicit approval.
"""

from __future__ import annotations

from typing import Optional

from assistant.execution import ToolExecutionService
from assistant.intent_router import AssistantIntent, AssistantIntentRouter
from assistant.modes.developer_mode import DeveloperMode
from assistant.modes.personal_mode import PersonalMode
from assistant.planning import ToolPlanningService


class AssistantOrchestrator:
    def __init__(self) -> None:
        self.router = AssistantIntentRouter()
        self._personal: Optional[PersonalMode] = None
        self._developer: Optional[DeveloperMode] = None
        self._planner: Optional[ToolPlanningService] = None
        self._executor: Optional[ToolExecutionService] = None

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

    @property
    def planner(self) -> ToolPlanningService:
        if self._planner is None:
            self._planner = ToolPlanningService()
        return self._planner

    @property
    def executor(self) -> ToolExecutionService:
        if self._executor is None:
            self._executor = ToolExecutionService()
        return self._executor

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

        For personal requests, the orchestrator first attempts to build
        a tool plan. If tools are needed, plan details are returned so
        the caller can execute them via ``/api/assistant/execute``. If
        no tools are needed, the request falls through to the regular
        personal conversation handler.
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

        # Personal Assistant Mode: try tool planning first.
        plan = self.planner.plan(user_id, message)

        # If clarification is needed, return it for the user to answer.
        if plan.clarification_needed:
            return {
                "message": (
                    plan.clarification_question
                    or "I need more information to help with that."
                ),
                "session_id": session_id,
                "mode": "personal",
                "intent": "personal_chat",
                "clarification_needed": True,
                "clarification_question": plan.clarification_question,
            }

        # If the plan has steps, return plan info for execution.
        if plan.steps:
            return {
                "message": plan.explanation,
                "session_id": session_id,
                "mode": "personal",
                "intent": "personal_chat",
                "plan": {
                    "intent": plan.intent,
                    "explanation": plan.explanation,
                    "steps": [
                        {
                            "step": s.step,
                            "tool": s.tool,
                            "description": s.description,
                            "arguments": s.arguments,
                            "requires_approval": s.requires_approval,
                            "depends_on": s.depends_on,
                        }
                        for s in plan.steps
                    ],
                },
                "plan_available": True,
            }

        # No tools needed: regular personal conversation with memory.
        return self.personal.handle(user_id, message, session_id, db)
