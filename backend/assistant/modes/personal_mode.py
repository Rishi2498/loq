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
from assistant import crud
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
        the assistant reply is persisted together with a durable memory
        extraction job (one transaction). Proposals are produced later by
        the scheduler and reviewed explicitly by the user.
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

        # Persist the assistant reply AND enqueue the memory extraction job
        # in ONE transaction: either both exist or neither does, so a crash
        # can never leave a reply whose memory candidates were silently lost
        # (or a job pointing at a reply that was never saved).
        #
        # Extraction itself no longer runs here. It used to cost a second,
        # synchronous LLM call inside the request and its proposals were
        # only returned inline (lost if the client ignored them). The
        # scheduler now processes the job and stores durable pending
        # proposals that the user reviews explicitly.
        extraction = "skipped"
        try:
            assistant_message = convo_crud.add_message(
                db, user_id, session.id,
                type("MC", (), {"role": "assistant", "content": reply, "created_at": None})(),
                commit=False,
            )
            # Gate on the user's own words: assistant boilerplate such as
            # "I'm happy to help" must not make every chat look memory-worthy.
            if self.extractor.is_memory_worthy(message):
                crud.enqueue_memory_extraction_job(
                    db,
                    user_id=user_id,
                    conversation_text=f"User: {message}\nAssistant: {reply}",
                    session_id=session.id,
                    source_message_id=assistant_message.id,
                    commit=False,
                )
                extraction = "queued"
            db.commit()
        except Exception:
            db.rollback()
            raise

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
            # Proposals are produced later by the scheduler and reviewed in
            # the proposal inbox; none are returned inline any more.
            "memory_proposals": [],
            "memory_extraction": extraction,
        }
