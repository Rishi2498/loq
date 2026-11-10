"""Personal Assistant Mode.

Handles general-purpose conversation using the central LLMService with
persistent session history and long-term personal memory. Never invokes
the CollaborationEngine or any Developer Mode agent.
"""

from __future__ import annotations

from typing import List, Optional

from services.service_container import get_services
from config.settings import settings

from assistant import conversation as convo_crud
from assistant.db import get_db
from assistant.memory.extraction import MemoryExtractionService
from assistant.memory.retrieval import MemoryRetrievalService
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
        self.extractor = MemoryExtractionService()
        self.retriever = MemoryRetrievalService()

    def handle(self, user_id: str, message: str, session_id: Optional[str], db) -> dict:
        """Process a personal chat message and return a reply.

        ``db`` is an open SQLAlchemy session. The session is created or
        resolved here, relevant memories are retrieved and included in
        the system prompt as stored user facts, the LLM is called, and
        the assistant reply is persisted. Memory extraction proposals
        are computed from the user+assistant exchange and returned so
        the caller can surface them for user review.
        """
        # Resolve or create the conversation session.
        if session_id:
            session = convo_crud.get_session(db, user_id, session_id)
            if session is None:
                session = convo_crud.create_session(db, user_id, type("SC", (), {"title": None})())
        else:
            session = convo_crud.create_session(db, user_id, type("SC", (), {"title": None})())

        # Persist the user message.
        convo_crud.add_message(
            db, user_id, session.id,
            type("MC", (), {"role": "user", "content": message, "created_at": None})(),
        )

        # Retrieve relevant personal memories (owner-scoped).
        memories = self.retriever.retrieve(user_id, message, db=db)
        memory_context = self.retriever.format_for_prompt(memories)

        # Build system prompt: base instructions + stored user facts.
        system_prompt = PERSONAL_SYSTEM_PROMPT
        if memory_context:
            system_prompt = (
                PERSONAL_SYSTEM_PROMPT
                + "\n\n"
                + memory_context
                + "\n"
            )

        # Load conversation history for the LLM.
        messages = convo_crud.get_messages(db, user_id, session.id, limit=50)
        history: List[dict] = [
            {"role": m.role, "content": m.content} for m in messages[:-1]
        ]

        # Call the central LLMService (no CollaborationEngine).
        reply = self.llm.generate(
            model=settings.DEFAULT_MODEL,
            system_prompt=system_prompt,
            user_prompt=message,
            history=history,
            temperature=0.4,
        )

        # Persist the assistant reply.
        convo_crud.add_message(
            db, user_id, session.id,
            type("MC", (), {"role": "assistant", "content": reply, "created_at": None})(),
        )

        # Extract candidate memories from the user+assistant exchange.
        # Proposals are NOT auto-saved; they are returned for user review.
        exchange_text = f"User: {message}\nAssistant: {reply}"
        proposals = self.extractor.extract(
            user_id=user_id,
            conversation_text=exchange_text,
            session_id=session.id,
            db=db,
        )

        return {
            "message": reply,
            "session_id": session.id,
            "mode": "personal",
            "intent": "personal_chat",
            "memories_used": [
                {
                    "id": m.id,
                    "category": m.category,
                    "content": m.content,
                    "importance_score": m.importance_score,
                    "confidence_score": m.confidence_score,
                }
                for m in memories
            ],
            "memory_proposals": [
                {
                    "category": p.category,
                    "content": p.content,
                    "source_reference": p.source_reference,
                    "importance_score": p.importance_score,
                    "confidence_score": p.confidence_score,
                    "reason": p.reason,
                }
                for p in proposals
            ],
        }
