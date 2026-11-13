"""Pydantic schemas for the personal assistant API.

All write schemas intentionally omit ``user_id``: the owner identity is
resolved server-side from the trusted ``X-User-Id`` header (see
``assistant.security``), never from the request payload.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Conversation sessions
# ---------------------------------------------------------------------------

class SessionCreate(BaseModel):
    title: Optional[str] = None


class SessionResponse(BaseModel):
    id: str
    user_id: str
    title: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MessageCreate(BaseModel):
    role: str = Field(..., description="user | assistant | system")
    content: str


class MessageResponse(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Personal tasks
# ---------------------------------------------------------------------------

class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    due_at: Optional[datetime] = None
    status: str = Field(default="pending", max_length=20)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    due_at: Optional[datetime] = None
    status: Optional[str] = Field(default=None, max_length=20)


class TaskResponse(BaseModel):
    id: str
    user_id: str
    title: str
    description: str
    due_at: Optional[datetime] = None
    status: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Personal notes
# ---------------------------------------------------------------------------

class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(default="", max_length=100000)


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, max_length=100000)


class NoteResponse(BaseModel):
    id: str
    user_id: str
    title: str
    content: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Personal reminders
# ---------------------------------------------------------------------------

REMINDER_STATUSES = ("scheduled", "due", "snoozed", "completed", "cancelled", "failed")


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    due_at: datetime
    timezone: Optional[str] = Field(default=None, max_length=64)
    related_task_id: Optional[str] = None


class ReminderSnooze(BaseModel):
    minutes: int = Field(..., ge=1, le=10080, description="Snooze duration in minutes (max 7 days)")


class ReminderResponse(BaseModel):
    id: str
    user_id: str
    title: str
    due_at: datetime
    timezone: str
    status: str
    completed_at: Optional[datetime] = None
    last_notified_at: Optional[datetime] = None
    related_task_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# In-app notifications
# ---------------------------------------------------------------------------

class NotificationResponse(BaseModel):
    id: str
    user_id: str
    type: str
    title: str
    body: str
    reminder_id: Optional[str] = None
    due_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    read_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UnreadCountResponse(BaseModel):
    unread_count: int


# ---------------------------------------------------------------------------
# Personal chat
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: Optional[str] = None
    mode: str = Field(default="personal", description="personal | developer")


class ChatResponse(BaseModel):
    message: str
    session_id: str
    mode: str
    intent: str
    memories_used: list[dict] = []
    memory_proposals: list[dict] = []
    plan_available: bool = False
    plan: Optional[dict] = None
    clarification_needed: bool = False
    clarification_question: Optional[str] = None


# ---------------------------------------------------------------------------
# Tool execution
# ---------------------------------------------------------------------------

class ToolExecuteRequest(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolExecuteResponse(BaseModel):
    ok: bool
    result: Any = None
    approval_required: bool = False
    approval_id: Optional[str] = None
    approval_status: str = "not_required"
    error: Optional[str] = None
    executed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class AssistantHealth(BaseModel):
    status: str
    mode: str = "personal-assistant"
    database: str = "sqlite"


# ---------------------------------------------------------------------------
# Personal long-term memory
# ---------------------------------------------------------------------------

MEMORY_CATEGORIES = ("profile", "preferences", "projects", "goals", "instructions", "important_fact")


class MemoryCreate(BaseModel):
    category: str = Field(default="important_fact", description="profile | preferences | projects | goals | instructions | important_fact")
    content: str = Field(..., min_length=1, max_length=10000)
    source_reference: Optional[str] = Field(default=None, max_length=200)
    importance_score: int = Field(default=5, ge=1, le=10)
    confidence_score: int = Field(default=5, ge=1, le=10)


class MemoryUpdate(BaseModel):
    category: Optional[str] = Field(default=None, max_length=50)
    content: Optional[str] = Field(default=None, min_length=1, max_length=10000)
    source_reference: Optional[str] = Field(default=None, max_length=200)
    importance_score: Optional[int] = Field(default=None, ge=1, le=10)
    confidence_score: Optional[int] = Field(default=None, ge=1, le=10)
    is_active: Optional[bool] = None


class MemoryResponse(BaseModel):
    id: str
    user_id: str
    category: str
    content: str
    source_reference: Optional[str] = None
    importance_score: int
    confidence_score: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_accessed_at: Optional[datetime] = None
    is_active: bool
    is_deleted: bool

    model_config = {"from_attributes": True}


class MemorySearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    category: Optional[str] = None
    limit: int = Field(default=10, ge=1, le=50)


class MemoryExtractionProposal(BaseModel):
    category: str
    content: str
    source_reference: Optional[str] = None
    importance_score: int = Field(ge=1, le=10)
    confidence_score: int = Field(ge=1, le=10)
    reason: Optional[str] = None


class MemoryExtractionResponse(BaseModel):
    proposals: list[MemoryExtractionProposal]


class MemoryReviewRequest(BaseModel):
    memory_id: Optional[str] = None
    action: str = Field(..., description="accept | reject | edit")
    content: Optional[str] = Field(default=None, max_length=10000)
    category: Optional[str] = Field(default=None, max_length=50)
    importance_score: Optional[int] = Field(default=None, ge=1, le=10)
    confidence_score: Optional[int] = Field(default=None, ge=1, le=10)


# ---------------------------------------------------------------------------
# Tool planning and execution
# ---------------------------------------------------------------------------

class ToolPlanStepRequest(BaseModel):
    step: int = Field(..., ge=1)
    tool: str
    description: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    depends_on: list[int] = Field(default_factory=list)


class ToolPlanRequest(BaseModel):
    intent: str
    explanation: str
    steps: list[ToolPlanStepRequest] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_question: Optional[str] = None


class ToolPlanResponse(BaseModel):
    intent: str
    explanation: str
    steps: list[ToolPlanStepRequest]
    clarification_needed: bool
    clarification_question: Optional[str] = None


class PlanAndExecuteRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    auto_execute_readonly: bool = Field(
        default=True,
        description="Automatically execute read-only steps without approval prompt",
    )


class PlanAndExecuteResponse(BaseModel):
    plan: ToolPlanResponse
    execution: Optional[dict] = None
    message: str
    requires_approval: bool = False
    pending_approvals: list[dict] = []


class ExecutionHistoryResponse(BaseModel):
    id: str
    session_id: Optional[str] = None
    tool_name: str
    step_order: Optional[int] = None
    depends_on: str
    inputs: str
    arguments_hash: Optional[str] = None
    approval_required: bool
    approval_status: str
    approval_expires_at: Optional[str] = None
    result: str
    error: str
    executed_at: Optional[str] = None


class PendingApprovalResponse(BaseModel):
    id: str
    tool_name: str
    inputs: str
    arguments_hash: Optional[str] = None
    approval_expires_at: Optional[str] = None
    expired: bool
    step_order: Optional[int] = None
    session_id: Optional[str] = None


