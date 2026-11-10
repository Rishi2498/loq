"""Personal Assistant Mode.

Handles general-purpose conversation using the central LLMService with
persistent session history. Never invokes the CollaborationEngine or any
Developer Mode agent.
"""

from __future__ import annotations

from typing import List

from services.service_container import get_services
from config.settings import settings

from assistant import conversation as convo_crud
from assistant.db import get_db
from assistant.security import current_user_id


PERSONAL_SYSTEM_PROMPT = """You are LOQ, a helpful personal assistant.

You operate in Personal Assistant Mode: you have natural, helpful
conversations with the user. You can help with tasks, notes, reminders,
and general questions.

Do NOT:
- generate, modify, or review software code
- invoke the Developer Mode coding pipeline (Planner, Coder, Reviewer, ...)
- execute shell commands or filesystem operations
- claim abilities you do not have (email, calendar, telephony) unless
  those integrations are explicitly available

Be concise and friendly. If the user asks you to build software, tell
them to switch to Developer Mode.
"""


class PersonalMode:
    def __init__(self) -> None:
        self.llm = get_services().llm

    def handle(self, user_id: str, message: str, session_id: str | None, db) -> dict:
        """Process a personal chat message and return a reply.

        ``db`` is an open SQLAlchemy session. The session is created or
        resolved here, the user message is persisted, the LLM is called
        with conversation history, and the assistant reply is persisted.
        """
        from assistant import models

        # Resolve or create the conversation session.
        if session_id:
            session = convo_crud.get_session(db, user_id, session_id)
            if session is None:
                # Session id invalid or not owned: create a fresh one.
                session = convo_crud.create_session(db, user_id, type("SC", (), {"title": None})())
        else:
            session = convo_crud.create_session(db, user_id, type("SC", (), {"title": None})())

        # Persist the user message.
        convo_crud.add_message(
            db, user_id, session.id,
            type("MC", (), {"role": "user", "content": message, "created_at": None})(),
        )

        # Load conversation history for the LLM.
        messages = convo_crud.get_messages(db, user_id, session.id, limit=50)
        history: List[dict] = [
            {"role": m.role, "content": m.content} for m in messages[:-1]
        ]  # exclude the just-added user message (it's the current prompt)

        # Call the central LLMService (no CollaborationEngine).
        reply = self.llm.generate(
            model=settings.DEFAULT_MODEL,
            system_prompt=PERSONAL_SYSTEM_PROMPT,
            user_prompt=message,
            history=history,
            temperature=0.4,
        )

        # Persist the assistant reply.
        convo_crud.add_message(
            db, user_id, session.id,
            type("MC", (), {"role": "assistant", "content": reply, "created_at": None})(),
        )

        return {
            "message": reply,
            "session_id": session.id,
            "mode": "personal",
            "intent": "personal_chat",
        }
