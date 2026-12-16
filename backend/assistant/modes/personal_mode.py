"""Personal Assistant Mode.

Handles general-purpose conversation using the central LLMService with
persistent session history and long-term personal memory. Never invokes
the CollaborationEngine or any Developer Mode agent.
"""

from __future__ import annotations

from typing import List, Optional

import services.service_container as _service_container
from config.settings import settings
from sqlalchemy.exc import IntegrityError

from assistant import models
from assistant import conversation as convo_crud
from assistant.crud import create_memory_proposals_notification, enqueue_memory_extraction_job
from assistant.db import get_db
from assistant.memory.extraction import MemoryExtractionService
from assistant.memory.retrieval import MemoryRetrievalService
from assistant.models import _new_id
from assistant.security import current_user_id


PERSONAL_SYSTEM_PROMPT = """You are LOQ, one unified assistant.

Help with conversation, tasks, notes, reminders, research, voice, connected
integrations, and software work through the existing tools and governed
workflows. Software changes and command execution use the same assistant
experience with the existing permissions, approvals, and audit trail. Do not
tell the user to switch modes.

If a tool or integration is unavailable, disconnected, or unconfigured, say
exactly what is unavailable and give the concrete next step. Never claim that
an integration worked or that an action succeeded when it did not.

Be concise, friendly, and truthful about completed work.
"""


class PersonalMode:
    def __init__(self, llm=None) -> None:
        self._llm = llm
        self.extractor = MemoryExtractionService()
        self.retriever = MemoryRetrievalService()

    @property
    def llm(self):
        if self._llm is not None:
            return self._llm
        return _service_container.get_services().llm

    @llm.setter
    def llm(self, value) -> None:
        self._llm = value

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
            think=False,
        )

        # Persist the assistant reply and enqueue a memory extraction job
        # atomically: both succeed or neither does.
        exchange_text = f"User: {message}\nAssistant: {reply}"
        assistant_message = models.ConversationMessage(
            id=_new_id(),
            session_id=session.id,
            role="assistant",
            content=reply,
        )
        db.add(assistant_message)
        try:
            nested = db.begin_nested()
            enqueue_memory_extraction_job(
                db,
                user_id=user_id,
                conversation_text=exchange_text,
                session_id=session.id,
                commit=False,
            )
            nested.commit()
        except IntegrityError:
            nested.rollback()
            db.rollback()
            raise
        db.commit()
        db.refresh(assistant_message)

        # Extract proposals synchronously; only notify if proposals exist.
        # Users must not be notified before proposals actually exist.
        proposals = self.extractor.extract(
            user_id=user_id,
            conversation_text=exchange_text,
            session_id=session.id,
            db=db,
        )
        if proposals:
            create_memory_proposals_notification(db, user_id)
            db.commit()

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
