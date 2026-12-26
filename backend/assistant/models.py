"""SQLAlchemy ORM models for the personal assistant.

Every model is user-scoped via ``user_id``. Personal assistant data is
logically and physically separate from Developer Mode project memory
(ChromaDB).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.types import TypeDecorator

from assistant.db import Base


class UTCDateTime(TypeDecorator):
    """Store datetimes as UTC; SQLite returns naive values so reattach UTC on read."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def _new_id() -> str:
    return uuid.uuid4().hex


class ConversationSession(Base):
    """A persistent personal conversation session."""

    __tablename__ = "conversation_sessions"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    title = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    messages = relationship(
        "ConversationMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConversationMessage.created_at",
    )


class ConversationMessage(Base):
    """One message inside a conversation session."""

    __tablename__ = "conversation_messages"

    id = Column(String, primary_key=True, default=_new_id)
    session_id = Column(
        String, ForeignKey("conversation_sessions.id"), nullable=False, index=True
    )
    role = Column(String, nullable=False)  # user | assistant | system
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    session = relationship("ConversationSession", back_populates="messages")


class PersonalTask(Base):
    """A personal task owned by a user."""

    __tablename__ = "personal_tasks"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    due_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String, default="pending")  # pending | in_progress | done | cancelled
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class PersonalNote(Base):
    """A personal note owned by a user."""

    __tablename__ = "personal_notes"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    title = Column(String, nullable=False)
    content = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class PersonalUser(Base):
    """A registered application user with hashed password credentials.

    Personal users are distinct from Developer Mode identities. Each user
    owns their own tasks, notes, memories, reminders, notifications and
    conversation sessions. Passwords are stored as bcrypt hashes.
    """

    __tablename__ = "personal_users"

    id = Column(String, primary_key=True, default=_new_id)
    email = Column(String, nullable=False, unique=True, index=True)
    username = Column(String, nullable=False, unique=True, index=True)
    password_hash = Column(String, nullable=False)
    is_active = Column(Integer, default=1, nullable=False)
    is_superuser = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class PersonalReminder(Base):
    """A scheduled reminder owned by a user.

    Distinct from ``PersonalTask``: a reminder is a point-in-time alert
    (due_at + notification delivery), a task is a work item. Timestamps
    are stored timezone-aware in UTC; ``timezone`` preserves the wall
    clock the user meant for display and scheduling.
    """

    __tablename__ = "personal_reminders"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    title = Column(String, nullable=False)
    due_at = Column(UTCDateTime, nullable=False, index=True)
    timezone = Column(String, nullable=False, default="Asia/Kolkata")
    # scheduled | due | snoozed | completed | cancelled | failed
    status = Column(String, default="scheduled", index=True)
    completed_at = Column(UTCDateTime, nullable=True)
    last_notified_at = Column(UTCDateTime, nullable=True)
    related_task_id = Column(String, nullable=True, index=True)
    created_at = Column(UTCDateTime, server_default=func.now())
    updated_at = Column(UTCDateTime, onupdate=func.now())


class Notification(Base):
    """One in-app notification, delivered once per reminder cycle.

    ``due_at`` acts as the reminder cycle key: a snooze moves the
    reminder's ``due_at``, so the (reminder_id, due_at) pair is unique
    and the scheduler can never deliver the same due cycle twice even
    across restarts or concurrent workers.
    """

    __tablename__ = "assistant_notifications"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    type = Column(String, nullable=False, default="reminder_due")
    title = Column(String, nullable=False)
    body = Column(Text, default="")
    reminder_id = Column(String, index=True, nullable=True)
    due_at = Column(UTCDateTime, nullable=True)
    created_at = Column(UTCDateTime, server_default=func.now())
    read_at = Column(UTCDateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("reminder_id", "due_at", name="uq_notification_reminder_cycle"),
    )


class ToolExecution(Base):
    """Audit record of a typed tool execution.

    Kept in the assistant database (separate from Developer Mode memory)
    for traceability and approval auditing. Each row represents one step
    in a tool execution plan, linked to a conversation session.
    """

    __tablename__ = "tool_executions"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    session_id = Column(String, nullable=True, index=True)  # conversation session this step belongs to
    tool_name = Column(String, index=True, nullable=False)
    step_order = Column(Integer, nullable=True)  # execution order within a plan
    depends_on = Column(Text, nullable=True)  # JSON list of execution ids this step depends on
    # Validated inputs, serialised as JSON text.
    inputs = Column(Text, default="")
    arguments_hash = Column(String, nullable=True)  # SHA-256 of validated inputs for approval invalidation
    approval_required = Column(Integer, default=0)  # boolean
    approval_status = Column(String, default="not_required")  # not_required | pending | approved | denied | expired
    approval_expires_at = Column(DateTime(timezone=True), nullable=True)  # when approval expires
    execution_claimed_at = Column(DateTime(timezone=True), nullable=True)  # when approval was claimed for execution (single-use)
    result = Column(Text, default="")  # serialised result or error
    error = Column(Text, default="")
    executed_at = Column(DateTime(timezone=True), server_default=func.now())


class RefreshToken(Base):
    """A refresh token for rotating access tokens.

    Refresh tokens are single-use: when rotated, the old token is
    revoked and a new one is issued. Revoked tokens are retained for
    audit and replay-detection.
    """

    __tablename__ = "refresh_tokens"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    token_hash = Column(String, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    replaced_by = Column(String, nullable=True)  # token id of the rotation successor
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserToken(Base):
    """A short-lived, single-use token for email verification or
    password reset.

    Tokens are identified by a random value, hashed before storage.
    Each token has a type ("email_verification" or "password_reset"),
    an expiry, and a used flag. Once used, the token cannot be reused.
    """

    __tablename__ = "user_tokens"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    token_hash = Column(String, nullable=False, index=True)
    token_type = Column(String, nullable=False)  # email_verification | password_reset
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # A user can have at most one unused token of each type.
        # (Not enforced at DB level for simplicity; enforced in CRUD.)
    )


class AgentPlan(Base):
    """A structured, multi-step execution plan owned by a user.

    The agent orchestrator creates an ``AgentPlan`` for complex user
    requests that require multiple tool steps. Each plan carries an
    ordered list of :class:`AgentSubtask` rows, a status lifecycle, and
    execution results. Plans are persisted so they can be resumed after
    interruption and audited after completion.
    """

    __tablename__ = "agent_plans"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    goal = Column(String, nullable=False)  # original user request
    status = Column(
        String, default="pending", index=True
    )  # pending | planning | ready | running | waiting_for_approval | completed | failed | cancelled
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    subtasks = relationship(
        "AgentSubtask",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="AgentSubtask.step_order",
    )


class AgentSubtask(Base):
    """One step within an :class:`AgentPlan`.

    A subtask references a registered tool (when applicable), declares
    its dependencies, carries input/output payloads, and tracks its own
    status and retry count. A subtask may only execute after all of its
    dependencies have completed successfully.
    """

    __tablename__ = "agent_subtasks"

    id = Column(String, primary_key=True, default=_new_id)
    plan_id = Column(
        String, ForeignKey("agent_plans.id"), nullable=False, index=True
    )
    step_order = Column(Integer, nullable=False)  # 1-based execution order
    description = Column(String, nullable=False)
    tool = Column(String, nullable=True)  # registered tool name, if applicable
    depends_on = Column(Text, nullable=True)  # JSON list of subtask ids
    status = Column(
        String, default="pending", index=True
    )  # pending | ready | running | waiting_for_approval | completed | failed | skipped | cancelled
    input = Column(Text, nullable=True)  # serialised tool arguments
    output = Column(Text, nullable=True)  # serialised tool result
    error = Column(Text, nullable=True)  # error message, if failed
    retry_count = Column(Integer, default=0)  # number of retries attempted
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    plan = relationship("AgentPlan", back_populates="subtasks")


class PersonalMemory(Base):
    """A persistent personal long-term memory record owned by a user.

    Kept in the assistant database (SQLite) and is logically and
    physically separate from Developer Mode project memory (ChromaDB
    ``project_memory`` collection). Every row is user-scoped via
    ``user_id`` and every query filters by it.
    """

    __tablename__ = "personal_memories"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    category = Column(String, nullable=False, default="important_fact")
    content = Column(Text, nullable=False)
    source_reference = Column(String, nullable=True)  # conversation/message id where the memory came from
    importance_score = Column(Integer, default=5)  # 1-10
    confidence_score = Column(Integer, default=5)  # 1-10
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_accessed_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Integer, default=1)  # boolean
    is_deleted = Column(Integer, default=0)  # boolean soft-delete flag


class MemoryExtractionJob(Base):
    """Durable, owner-scoped job for async memory extraction.

    Stores only the minimum text snapshot needed for extraction. The
    ``request_key`` is an idempotency key so duplicate enqueue attempts
    for the same owner/request do not create duplicate jobs.
    """

    __tablename__ = "memory_extraction_jobs"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    session_id = Column(String, index=True, nullable=True)
    source_message_id = Column(String, index=True, nullable=True)
    request_key = Column(String, nullable=False)
    conversation_text = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="pending", index=True)  # pending|running|done|failed|dead|skipped
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_run_at = Column(UTCDateTime, nullable=True, index=True)
    claimed_at = Column(UTCDateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(UTCDateTime, server_default=func.now())
    updated_at = Column(UTCDateTime, onupdate=func.now())
    completed_at = Column(UTCDateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_memory_extraction_job_request"),
    )


class MemoryProposalItem(Base):
    """A pending memory proposal awaiting explicit user review.

    Rows are created only by extraction workers and never auto-converted
    into :class:`PersonalMemory`. Owner scope is enforced on every query.
    """

    __tablename__ = "memory_proposal_items"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, index=True, nullable=False)
    job_id = Column(String, ForeignKey("memory_extraction_jobs.id"), index=True, nullable=False)
    session_id = Column(String, index=True, nullable=True)
    source_message_id = Column(String, index=True, nullable=True)
    category = Column(String, nullable=False, default="important_fact")
    content = Column(Text, nullable=False)
    source_reference = Column(String, nullable=True)
    importance_score = Column(Integer, default=5)
    confidence_score = Column(Integer, default=5)
    reason = Column(Text, nullable=True)
    content_hash = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending", index=True)  # pending|accepted|rejected
    resolved_at = Column(UTCDateTime, nullable=True)
    accepted_memory_id = Column(String, nullable=True)
    created_at = Column(UTCDateTime, server_default=func.now())
    updated_at = Column(UTCDateTime, onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("job_id", "content_hash", name="uq_memory_proposal_job_content"),
    )


class AIProviderConfig(Base):
    """Installation-wide configuration for one AI provider.

    ``encrypted_key`` holds the API key encrypted with ``services.secret_box``;
    the plaintext key is never stored or returned by the API. ``key_hint`` is
    a masked display value (last 4 characters only).
    """

    __tablename__ = "ai_provider_config"

    provider = Column(String, primary_key=True)
    encrypted_key = Column(Text, nullable=True)
    key_hint = Column(String, nullable=True)
    selected_model = Column(String, nullable=True)
    is_default = Column(Integer, nullable=False, default=0)
    updated_at = Column(UTCDateTime, server_default=func.now(), onupdate=func.now())
