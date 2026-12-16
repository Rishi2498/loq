"""FastAPI routes for the Personal Assistant Mode.

Mounted under ``/api/assistant``. Developer Mode routes under ``/api``
are unchanged.

All mutating endpoints resolve the owner identity from the trusted
``X-User-Id`` header (see ``assistant.security.current_user_id``), never
from the request body.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from assistant import conversation as convo_crud
from assistant import crud
from assistant import models
from assistant.db import get_db
from assistant.execution import ToolExecutionService
from assistant.memory.extraction import MemoryExtractionService, contains_secret
from assistant.memory.retrieval import MemoryRetrievalService
from assistant.models import PersonalMemory, ToolExecution, Notification
from assistant.orchestrator import AssistantOrchestrator
from assistant.planning import ToolPlan, ToolPlanningService
from assistant.agent_orchestrator import AgentOrchestrator
from assistant.schemas import (
    ChatRequest, ChatResponse, TaskCreate, TaskResponse, TaskUpdate,
    NoteCreate, NoteResponse, NoteUpdate, SessionCreate, SessionResponse,
    MessageCreate, MessageResponse, ToolExecuteRequest, ToolExecuteResponse,
    AssistantHealth,
    MemoryCreate, MemoryUpdate, MemoryResponse, MemorySearchRequest,
    MemoryExtractionResponse, MemoryReviewRequest,
    MemoryProposalItemResponse, MemoryProposalReviewRequest,
    ToolPlanResponse, PlanAndExecuteRequest, PlanAndExecuteResponse,
    ExecutionHistoryResponse, PendingApprovalResponse, ToolPlanStepRequest,
    ReminderCreate, ReminderResponse, ReminderSnooze, NotificationResponse,
    UnreadCountResponse,
    AgentPlanCreate, AgentPlanResponse, AgentPlanListResponse,
    AgentSubtaskResponse, AgentApproveRequest, AgentPlanExecuteRequest,
)
from assistant.security import current_user_id
from assistant.timeparse import resolve_due_at
from assistant.tools import registry as tool_registry
from config.settings import settings
import services.service_container as _service_container

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])

_orchestrator = AssistantOrchestrator()
_agent_orchestrator = AgentOrchestrator()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@router.get("/health", response_model=AssistantHealth)
def assistant_health() -> AssistantHealth:
    return AssistantHealth(status="healthy", database="sqlite")


# ---------------------------------------------------------------------------
# Conversation sessions
# ---------------------------------------------------------------------------

@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    data: SessionCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = convo_crud.create_session(db, user_id, data)
    return SessionResponse.model_validate(session)


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    limit: int = 50,
) -> list[SessionResponse]:
    sessions = convo_crud.list_sessions(db, user_id, limit=limit)
    return [SessionResponse.model_validate(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = convo_crud.get_session(db, user_id, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionResponse.model_validate(session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    ok = convo_crud.delete_session(db, user_id, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Session not found")
    return None


# ---------------------------------------------------------------------------
# Session messages
# ---------------------------------------------------------------------------

@router.get("/sessions/{session_id}/messages", response_model=list[MessageResponse])
def list_messages(
    session_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    limit: int = 100,
) -> list[MessageResponse]:
    messages = convo_crud.get_messages(db, user_id, session_id, limit=limit)
    return [MessageResponse.model_validate(m) for m in messages]


@router.post("/sessions/{session_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def add_message(
    session_id: str = Path(...),
    data: MessageCreate = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MessageResponse:
    message = convo_crud.add_message(db, user_id, session_id, data)
    return MessageResponse.model_validate(message)


# ---------------------------------------------------------------------------
# Personal chat (never touches the CollaborationEngine)
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=ChatResponse)
def chat(
    data: ChatRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Personal conversation.

    Routes through the AssistantOrchestrator. Developer Mode requests
    are delegated to the existing CollaborationEngine; personal requests
    are answered by the central LLMService with session history.
    """
    result = _orchestrator.route(
        user_id=user_id,
        message=data.message,
        session_id=data.session_id,
        mode=data.mode,
        db=db,
    )
    return ChatResponse(
        message=result.get("message", ""),
        session_id=result.get("session_id", ""),
        mode=result.get("mode", "personal"),
        intent=result.get("intent", "personal_chat"),
        memories_used=result.get("memories_used", []),
        memory_proposals=result.get("memory_proposals", []),
        plan_available=bool(result.get("plan_available", False)),
        plan=result.get("plan"),
        clarification_needed=bool(result.get("clarification_needed", False)),
        clarification_question=result.get("clarification_question"),
        self_evolution_operation=result.get("self_evolution_operation"),
    )


# ---------------------------------------------------------------------------
# Streaming personal chat
#
# Streams LLM tokens to the client as they arrive via SSE ``chat_delta``
# frames, followed by a single ``completed`` frame. Conversation history
# and memory extraction are persisted once the stream finishes, exactly
# as the blocking /chat endpoint does. This keeps the UI responsive: the
# first token is shown as soon as the model produces it, not after the
# whole response is synthesized.
# ---------------------------------------------------------------------------

@router.post("/chat/stream")
async def chat_stream(
    data: ChatRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    """Stream a personal chat reply token-by-token via SSE."""
    import time as _time
    t0 = _time.perf_counter()
    t = {"request_received_s": 0.0}

    session_id = data.session_id or ""

    # Resolve/create the session up front so history is available.
    t_auth_db = _time.perf_counter()
    if session_id:
        session = convo_crud.get_session(db, user_id, session_id)
        if session is None:
            session = convo_crud.create_session(
                db, user_id, type("SC", (), {"title": None})()
            )
    else:
        session = convo_crud.create_session(
            db, user_id, type("SC", (), {"title": None})()
        )

    # Persist the user message immediately.
    convo_crud.add_message(
        db, user_id, session.id,
        type("MC", (), {"role": "user", "content": data.message, "created_at": None})(),
    )
    t["session_and_user_msg_s"] = round(_time.perf_counter() - t_auth_db, 3)

    # Retrieve relevant personal memories (owner-scoped).
    t_mem = _time.perf_counter()
    memories = MemoryRetrievalService().retrieve(user_id, data.message, db=db)
    memory_context = MemoryRetrievalService().format_for_prompt(memories)
    t["memory_retrieval_s"] = round(_time.perf_counter() - t_mem, 3)

    system_prompt = (
        "You are LOQ, one unified assistant. Reply conversationally and briefly. "
        "If the request needs code, tools, or execution, say it should use the "
        "governed workflow; never claim those capabilities do not exist."
    )
    if memory_context:
        system_prompt = system_prompt + "\n\n" + memory_context + "\n"

    # Load conversation history for the LLM.
    t_hist = _time.perf_counter()
    messages = convo_crud.get_messages(db, user_id, session.id, limit=50)
    history: list[dict] = [
        {"role": m.role, "content": m.content} for m in messages[:-1]
    ]
    t["history_load_s"] = round(_time.perf_counter() - t_hist, 3)

    llm = _service_container.get_services().llm
    t["pre_stream_total_s"] = round(_time.perf_counter() - t0, 3)

    async def stream_tokens():
        reply_parts: list[str] = []
        first_delta_s = None

        # Send an accepted frame so the client knows the stream started.
        yield (
            "data:"
            + __import__("json").dumps(
                {
                    "event": "accepted",
                    "session_id": session.id,
                    "mode": "personal",
                    "intent": "personal_chat",
                    "timings": t,
                }
            )
            + "\n\n"
        )

        try:
            t_ollama_start = _time.perf_counter()
            for chunk in llm.generate_stream(
                model=settings.DEFAULT_MODEL,
                system_prompt=system_prompt,
                user_prompt=data.message,
                history=history,
                temperature=0.4,
                think=False,
            ):
                if not chunk:
                    continue
                if first_delta_s is None:
                    first_delta_s = round(_time.perf_counter() - t0, 3)
                    t["ollama_request_to_first_token_s"] = round(_time.perf_counter() - t_ollama_start, 3)
                    t["first_api_delta_s"] = first_delta_s
                reply_parts.append(chunk)
                yield (
                    "data:"
                    + __import__("json").dumps(
                        {
                            "event": "chat_delta",
                            "session_id": session.id,
                            "data": {"delta": chunk},
                        }
                    )
                    + "\n\n"
                )
        except Exception as exc:  # noqa: BLE001
            yield (
                "data:"
                + __import__("json").dumps(
                    {
                        "event": "error",
                        "session_id": session.id,
                        "message": str(exc),
                        "timings": t,
                    }
                )
                + "\n\n"
            )
            return

        reply = "".join(reply_parts)

        # Persist assistant reply before extraction/completion (durability).
        t_post = _time.perf_counter()
        convo_crud.add_message(
            db, user_id, session.id,
            type("MC", (), {"role": "assistant", "content": reply, "created_at": None})(),
        )
        db.commit()
        t["assistant_persist_s"] = round(_time.perf_counter() - t_post, 3)

        t_extract = _time.perf_counter()
        proposals = MemoryExtractionService().extract(
            user_id=user_id,
            conversation_text=f"User: {data.message}\nAssistant: {reply}",
            session_id=session.id,
            db=db,
        )
        t["memory_extraction_s"] = round(_time.perf_counter() - t_extract, 3)
        t["total_s"] = round(_time.perf_counter() - t0, 3)

        yield (
            "data:"
            + __import__("json").dumps(
                {
                    "event": "completed",
                    "success": True,
                    "session_id": session.id,
                    "mode": "personal",
                    "intent": "personal_chat",
                    "data": {
                        "message": reply,
                        "session_id": session.id,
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
                        "timings": t,
                    },
                }
            )
            + "\n\n"
        )

    return StreamingResponse(
        stream_tokens(),
        media_type="text/event-stream",
    )


# ---------------------------------------------------------------------------
# Tasks (CRUD)
# ---------------------------------------------------------------------------

@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    data: TaskCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = crud.create_task(db, user_id, data)
    return TaskResponse.model_validate(task)


@router.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    limit: int = 100,
) -> list[TaskResponse]:
    tasks = crud.list_tasks(db, user_id, status=status, limit=limit)
    return [TaskResponse.model_validate(t) for t in tasks]


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = crud.get_task(db, user_id, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskResponse.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: str = Path(...),
    data: TaskUpdate = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = crud.update_task(db, user_id, task_id, data)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskResponse.model_validate(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    ok = crud.delete_task(db, user_id, task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Task not found")
    return None


# ---------------------------------------------------------------------------
# Notes (CRUD)
# ---------------------------------------------------------------------------

@router.post("/notes", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(
    data: NoteCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> NoteResponse:
    note = crud.create_note(db, user_id, data)
    return NoteResponse.model_validate(note)


@router.get("/notes", response_model=list[NoteResponse])
def list_notes(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    limit: int = 100,
) -> list[NoteResponse]:
    notes = crud.list_notes(db, user_id, limit=limit)
    return [NoteResponse.model_validate(n) for n in notes]


@router.get("/notes/{note_id}", response_model=NoteResponse)
def get_note(
    note_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> NoteResponse:
    note = crud.get_note(db, user_id, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return NoteResponse.model_validate(note)


@router.patch("/notes/{note_id}", response_model=NoteResponse)
def update_note(
    note_id: str = Path(...),
    data: NoteUpdate = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> NoteResponse:
    note = crud.update_note(db, user_id, note_id, data)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return NoteResponse.model_validate(note)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    note_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    ok = crud.delete_note(db, user_id, note_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Note not found")
    return None


# ---------------------------------------------------------------------------
# Tool execution (typed, approval-gated, audited)
# ---------------------------------------------------------------------------

@router.get("/tools")
def list_tools() -> list[dict]:
    return tool_registry.list_tools()


@router.post("/tools/{name}/execute", response_model=ToolExecuteResponse)
def execute_tool(
    name: str = Path(...),
    data: ToolExecuteRequest = ...,
    approved: bool = False,
    approval_id: Optional[str] = None,
    user_id: str = Depends(current_user_id),
) -> ToolExecuteResponse:
    """Execute a registered tool with strict input validation.

    ``approved`` is a query parameter set only by the approval endpoint
    (or a trusted client). It is never derived from the request body.
    ``approval_id`` optionally identifies a specific pending approval to
    consume; when omitted the most recent matching pending approval is
    used.
    """
    result = tool_registry.execute(
        user_id=user_id, name=name, arguments=data.arguments, approved=approved,
        approval_id=approval_id,
    )
    return ToolExecuteResponse(**result)


@router.post("/tools/{name}/approve")
def approve_tool(
    name: str = Path(...),
    user_id: str = Depends(current_user_id),
):
    """Mark the latest pending execution for ``name`` as approved.

    Returns the approval id so the client can re-call execute with
    ``approved=true``. In Phase 3 this becomes a full two-phase flow.
    """
    # Find the most recent pending execution for this user+tool.
    db = next(get_db())
    try:
        record = (
            db.query(ToolExecution)
            .filter(
                ToolExecution.user_id == user_id,
                ToolExecution.tool_name == name,
                ToolExecution.approval_status == "pending",
            )
            .order_by(ToolExecution.executed_at.desc())
            .first()
        )
        if record is None:
            raise HTTPException(status_code=404, detail="No pending approval")
        ok = tool_registry.approve(record.id, user_id)
        if not ok:
            raise HTTPException(status_code=409, detail="Approval failed")
        return {"approval_id": record.id, "status": "approved"}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Tool planning and execution (Phase 2B)
# ---------------------------------------------------------------------------

_planner = ToolPlanningService()
_executor = ToolExecutionService()


@router.post("/plan", response_model=ToolPlanResponse)
def plan_tools(
    data: PlanAndExecuteRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ToolPlanResponse:
    """Analyze a user message and produce a tool execution plan.

    Does not execute any tools. Returns a validated plan that the
    client can review before asking for execution.
    """
    # Retrieve relevant memories for planning context.
    memories = _executor.retriever.retrieve(user_id, data.message, db=db)
    memory_dicts = [
        {
            "id": m.id,
            "category": m.category,
            "content": m.content,
            "importance_score": m.importance_score,
            "confidence_score": m.confidence_score,
        }
        for m in memories
    ]

    plan = _planner.plan(user_id, data.message, memory_dicts)

    return ToolPlanResponse(
        intent=plan.intent,
        explanation=plan.explanation,
        steps=[
            ToolPlanStepRequest(
                step=s.step,
                tool=s.tool,
                description=s.description,
                arguments=s.arguments,
                requires_approval=s.requires_approval,
                depends_on=s.depends_on,
            )
            for s in plan.steps
        ],
        clarification_needed=plan.clarification_needed,
        clarification_question=plan.clarification_question,
    )


@router.post("/execute", response_model=PlanAndExecuteResponse)
async def execute_plan(
    data: PlanAndExecuteRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> PlanAndExecuteResponse:
    """Plan and execute tools for a user message.

    Read-only steps are executed automatically if
    ``auto_execute_readonly`` is true. Steps requiring approval return
    a pending approval that the client must confirm via
    ``/api/assistant/approvals/{id}/approve`` before execution.
    """
    if data.plan is not None:
        plan = ToolPlan(
            intent=data.plan.intent,
            explanation=data.plan.explanation,
            steps=[ToolPlanStep(**s.model_dump()) for s in data.plan.steps],
            clarification_needed=data.plan.clarification_needed,
            clarification_question=data.plan.clarification_question,
        )
    else:
        # Retrieve relevant memories for planning context.
        memories = _executor.retriever.retrieve(user_id, data.message, db=db)
        memory_dicts = [
            {
                "id": m.id,
                "category": m.category,
                "content": m.content,
                "importance_score": m.importance_score,
                "confidence_score": m.confidence_score,
            }
            for m in memories
        ]

        plan = _planner.plan(user_id, data.message, memory_dicts)

    # If clarification is needed, return without executing.
    if plan.clarification_needed:
        return PlanAndExecuteResponse(
            plan=ToolPlanResponse(
                intent=plan.intent,
                explanation=plan.explanation,
                steps=[
                    ToolPlanStepRequest(
                        step=s.step,
                        tool=s.tool,
                        description=s.description,
                        arguments=s.arguments,
                        requires_approval=s.requires_approval,
                        depends_on=s.depends_on,
                    )
                    for s in plan.steps
                ],
                clarification_needed=True,
                clarification_question=plan.clarification_question,
            ),
            execution=None,
            message=plan.clarification_question or "Please clarify your request.",
            requires_approval=False,
            pending_approvals=[],
        )

    # If no steps, answer conversationally.
    if not plan.steps:
        return PlanAndExecuteResponse(
            plan=ToolPlanResponse(
                intent=plan.intent,
                explanation=plan.explanation,
                steps=[],
                clarification_needed=False,
                clarification_question=None,
            ),
            execution=None,
            message=(
                "I can help with that directly. What would you like to "
                "know or do?"
            ),
            requires_approval=False,
            pending_approvals=[],
        )

    # Separate read-only and approval-requiring steps.
    readonly_steps = [
        s for s in plan.steps
        if not s.requires_approval
    ]
    approval_steps = [
        s for s in plan.steps
        if s.requires_approval
    ]

    execution_result = None
    requires_approval = False
    pending_approvals = []

    # Execute read-only steps automatically if allowed.
    if readonly_steps and data.auto_execute_readonly:
        readonly_plan = ToolPlan(
            intent=plan.intent,
            explanation=plan.explanation + " (read-only steps executed)",
            steps=readonly_steps,
        )
        execution_result = await _executor.execute_plan(
            readonly_plan, user_id, session_id=data.session_id, db=db
        )

    # For approval-requiring steps, create pending approval records
    # without executing.
    if approval_steps:
        requires_approval = True
        for s in approval_steps:
            tool = tool_registry.get(s.tool)
            if tool is None:
                continue
            # Validate arguments first.
            validated = None
            if tool.input_schema is not None:
                try:
                    validated = tool.validate(s.arguments)
                except Exception:
                    continue
            validated_dict = (
                validated.model_dump() if validated is not None else s.arguments
            )
            computed_hash = hashlib.sha256(
                json.dumps(validated_dict, sort_keys=True, default=str).encode()
            ).hexdigest()
            expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
            # Record a pending approval.
            approval_id = str(uuid.uuid4().hex)
            tool_registry._record(
                user_id, s.tool, validated_dict, approval_id,
                "pending", None,
                session_id=data.session_id,
                step_order=s.step,
                depends_on=list(s.depends_on),
                arguments_hash=computed_hash,
                approval_expires_at=expires_at,
            )
            pending_approvals.append(
                {
                    "id": approval_id,
                    "tool": s.tool,
                    "description": s.description,
                    "arguments": validated_dict,
                    "requires_approval": True,
                }
            )

    execution_dict = None
    if execution_result is not None:
        execution_dict = {
            "overall_ok": execution_result.overall_ok,
            "summary": execution_result.summary,
            "step_results": [
                {
                    "step": sr.step,
                    "tool": sr.tool,
                    "ok": sr.ok,
                    "result": sr.result,
                    "error": sr.error,
                    "approval_required": sr.approval_required,
                    "approval_status": sr.approval_status,
                    "execution_id": sr.execution_id,
                }
                for sr in execution_result.step_results
            ],
            "execution_ids": execution_result.execution_ids,
        }

    return PlanAndExecuteResponse(
        plan=ToolPlanResponse(
            intent=plan.intent,
            explanation=plan.explanation,
            steps=[
                ToolPlanStepRequest(
                    step=s.step,
                    tool=s.tool,
                    description=s.description,
                    arguments=s.arguments,
                    requires_approval=s.requires_approval,
                    depends_on=s.depends_on,
                )
                for s in plan.steps
            ],
            clarification_needed=False,
            clarification_question=None,
        ),
        execution=execution_dict,
        message=execution_result.summary if execution_result else (
            "Approval required for write operations."
            if requires_approval else "Plan ready."
        ),
        requires_approval=requires_approval,
        pending_approvals=pending_approvals,
    )


@router.get("/executions", response_model=list[ExecutionHistoryResponse])
def execution_history(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    session_id: Optional[str] = None,
    limit: int = 50,
) -> list[ExecutionHistoryResponse]:
    """Return tool execution history for a user."""
    records = _executor.get_execution_history(
        user_id, session_id=session_id, limit=limit, db=db
    )
    return [ExecutionHistoryResponse(**r) for r in records]


@router.get("/approvals/pending", response_model=list[PendingApprovalResponse])
def pending_approvals(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> list[PendingApprovalResponse]:
    """Return pending tool approvals for a user."""
    records = _executor.get_pending_approvals(user_id, db=db)
    return [PendingApprovalResponse(**r) for r in records]


@router.post("/approvals/{approval_id}/approve")
def approve_pending(
    approval_id: str = Path(...),
    user_id: str = Depends(current_user_id),
):
    """Approve a pending tool execution so it can be re-run with
    ``approved=true``.
    """
    ok = tool_registry.approve(approval_id, user_id)
    if not ok:
        raise HTTPException(
            status_code=404, detail="No pending approval found"
        )
    return {"approval_id": approval_id, "status": "approved"}


@router.post("/approvals/{approval_id}/reject")
def reject_pending(
    approval_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    """Reject a pending tool approval."""
    record = (
        db.query(ToolExecution)
        .filter(
            ToolExecution.id == approval_id,
            ToolExecution.user_id == user_id,
            ToolExecution.approval_status == "pending",
        )
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=404, detail="No pending approval found"
        )
    record.approval_status = "denied"
    db.commit()
    return {"approval_id": approval_id, "status": "denied"}


# ---------------------------------------------------------------------------
# Personal reminders (Phase 4A)
# ---------------------------------------------------------------------------

@router.post("/reminders", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED)
def create_reminder(
    data: ReminderCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    """Create a reminder. ``due_at`` must be in the future; naive
    timestamps are interpreted in ``timezone`` (or the configured
    development default) and stored as UTC."""
    tz_name = data.timezone or settings.ASSISTANT_DEFAULT_TIMEZONE
    try:
        due_utc = resolve_due_at(data.due_at, tz_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record = crud.create_reminder(
        db, user_id,
        type("RC", (), {
            "title": data.title,
            "due_at": due_utc,
            "timezone": tz_name,
            "related_task_id": data.related_task_id,
        })(),
    )
    return ReminderResponse.model_validate(record)


@router.get("/reminders", response_model=list[ReminderResponse])
def list_reminders(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    limit: int = 100,
) -> list[ReminderResponse]:
    reminders = crud.list_reminders(db, user_id, status=status, limit=limit)
    return [ReminderResponse.model_validate(r) for r in reminders]


@router.get("/reminders/{reminder_id}", response_model=ReminderResponse)
def get_reminder(
    reminder_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    reminder = crud.get_reminder(db, user_id, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return ReminderResponse.model_validate(reminder)


@router.post("/reminders/{reminder_id}/complete", response_model=ReminderResponse)
def complete_reminder(
    reminder_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    reminder = crud.complete_reminder(db, user_id, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return ReminderResponse.model_validate(reminder)


@router.post("/reminders/{reminder_id}/snooze", response_model=ReminderResponse)
def snooze_reminder(
    reminder_id: str = Path(...),
    data: ReminderSnooze = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    reminder = crud.snooze_reminder(db, user_id, reminder_id, data.minutes)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return ReminderResponse.model_validate(reminder)


@router.post("/reminders/{reminder_id}/cancel", response_model=ReminderResponse)
def cancel_reminder(
    reminder_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> ReminderResponse:
    reminder = crud.cancel_reminder(db, user_id, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return ReminderResponse.model_validate(reminder)


# ---------------------------------------------------------------------------
# In-app notifications (Phase 4A)
# ---------------------------------------------------------------------------

@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    unread_only: bool = False,
    limit: int = 50,
) -> list[NotificationResponse]:
    notifications = crud.list_notifications(
        db, user_id, unread_only=unread_only, limit=limit
    )
    return [NotificationResponse.model_validate(n) for n in notifications]


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    notification = crud.mark_notification_read(db, user_id, notification_id)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return NotificationResponse.model_validate(notification)


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
def unread_notification_count(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> UnreadCountResponse:
    """Return the count of unread notifications for the current user."""
    count = (
        db.query(models.Notification)
        .filter(
            models.Notification.user_id == user_id,
            models.Notification.read_at.is_(None),
        )
        .count()
    )
    return UnreadCountResponse(unread_count=count)


@router.post("/notifications/read-all", response_model=dict)
def mark_all_notifications_read(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    """Mark all unread notifications as read for the current user."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(models.Notification)
        .filter(
            models.Notification.user_id == user_id,
            models.Notification.read_at.is_(None),
        )
        .all()
    )
    for row in rows:
        row.read_at = now
    db.commit()
    return {"marked_read": len(rows)}


# ---------------------------------------------------------------------------
# Personal long-term memory
# ---------------------------------------------------------------------------

_extractor = MemoryExtractionService()
_retriever = MemoryRetrievalService()


@router.get("/memories", response_model=list[MemoryResponse])
def list_memories(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    category: Optional[str] = None,
    limit: int = 100,
) -> list[MemoryResponse]:
    memories = crud.list_memories(
        db, user_id, category=category, active_only=True, limit=limit
    )
    return [MemoryResponse.model_validate(m) for m in memories]


# ---------------------------------------------------------------------------
# Memory proposal review (M13.5C)
# ---------------------------------------------------------------------------


@router.get("/memories/proposals", response_model=list[MemoryProposalItemResponse])
def list_memory_proposals(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    status: Optional[str] = "pending",
    limit: int = 50,
) -> list[MemoryProposalItemResponse]:
    """List owner-scoped memory proposals awaiting review."""
    proposals = crud.list_memory_proposal_items(
        db, user_id, status=status, limit=limit
    )
    return [MemoryProposalItemResponse.model_validate(p) for p in proposals]


@router.post(
    "/memories/proposals/{proposal_id}/accept",
    response_model=MemoryResponse,
)
def accept_memory_proposal_route(
    proposal_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    """Accept a pending memory proposal, creating a PersonalMemory."""
    memory = crud.accept_memory_proposal(db, user_id, proposal_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Proposal not found or already resolved")
    return MemoryResponse.model_validate(memory)


@router.post(
    "/memories/proposals/{proposal_id}/reject",
    status_code=status.HTTP_204_NO_CONTENT,
)
def reject_memory_proposal_route(
    proposal_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    """Reject a pending memory proposal. No memory is created."""
    ok = crud.reject_memory_proposal(db, user_id, proposal_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Proposal not found or already resolved")
    return None


@router.get("/memories/{memory_id}", response_model=MemoryResponse)
def get_memory(
    memory_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    memory = crud.get_memory(db, user_id, memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    crud.record_memory_access(db, user_id, memory_id)
    return MemoryResponse.model_validate(memory)


@router.post("/memories", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory(
    data: MemoryCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    # Secrets are never stored.
    if contains_secret(data.content):
        raise HTTPException(
            status_code=400,
            detail="Memory content contains a secret and cannot be stored.",
        )
    memory = crud.create_memory(db, user_id, data)
    return MemoryResponse.model_validate(memory)


@router.patch("/memories/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: str = Path(...),
    data: MemoryUpdate = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    memory = crud.update_memory(db, user_id, memory_id, data)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return MemoryResponse.model_validate(memory)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
):
    ok = crud.delete_memory(db, user_id, memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return None


@router.post("/memories/search", response_model=list[MemoryResponse])
def search_memories(
    data: MemorySearchRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> list[MemoryResponse]:
    memories = crud.search_memories(
        db, user_id, data.query, category=data.category, limit=data.limit
    )
    return [MemoryResponse.model_validate(m) for m in memories]


@router.post("/memories/extract", response_model=MemoryExtractionResponse)
def extract_memories(
    data: MemorySearchRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryExtractionResponse:
    """Propose memories from free-form text (user reviews before saving)."""
    proposals = _extractor.extract(
        user_id=user_id,
        conversation_text=data.query,
        db=db,
    )
    return MemoryExtractionResponse(proposals=proposals)


@router.post("/memories/review", response_model=MemoryResponse)
def review_memory(
    data: MemoryReviewRequest,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    """Accept, reject, or edit a memory proposal.

    Proposals from ``/memories/extract`` are not stored automatically;
    this endpoint persists accepted/edited proposals as new memories or
    updates an existing memory when ``memory_id`` is provided.
    """
    if data.action not in ("accept", "reject", "edit"):
        raise HTTPException(status_code=400, detail="Invalid action")

    if data.action == "reject":
        # Nothing to store; no memory is created.
        raise HTTPException(status_code=404, detail="Memory proposal rejected")

    if not data.content or not data.content.strip():
        raise HTTPException(status_code=400, detail="Memory content is required.")

    # If a memory_id is given and it exists (owner-scoped), update it.
    if data.memory_id:
        existing = crud.get_memory(db, user_id, data.memory_id)
        if existing is not None:
            update_data = type(
                "MU",
                (),
                {
                    "category": data.category,
                    "content": data.content,
                    "importance_score": data.importance_score,
                    "confidence_score": data.confidence_score,
                    "is_active": data.is_active,
                },
            )()
            memory = crud.update_memory(db, user_id, data.memory_id, update_data)
            if memory is None:
                raise HTTPException(status_code=404, detail="Memory not found")
            return MemoryResponse.model_validate(memory)

    # Otherwise create a new memory.
    create_data = type(
        "MC",
        (),
        {
            "category": data.category or "important_fact",
            "content": data.content,
            "importance_score": data.importance_score or 5,
            "confidence_score": data.confidence_score or 5,
        },
    )()
    memory = crud.create_memory(db, user_id, create_data)
    return MemoryResponse.model_validate(memory)


# ---------------------------------------------------------------------------
# Agent plans (Phase 5)
# ---------------------------------------------------------------------------

def _plan_to_response(db: Session, user_id: str, plan: models.AgentPlan) -> AgentPlanResponse:
    """Build an AgentPlanResponse from a persisted plan and its subtasks."""
    subtasks = crud.list_subtasks(db, user_id, plan.id)
    subtask_responses = [
        AgentSubtaskResponse(
            id=s.id,
            plan_id=s.plan_id,
            step_order=s.step_order,
            description=s.description,
            tool=s.tool,
            depends_on=json.loads(s.depends_on or "[]"),
            status=s.status,
            input=json.loads(s.input) if s.input else None,
            output=json.loads(s.output) if s.output else None,
            error=s.error,
            retry_count=s.retry_count,
            created_at=s.created_at,
            updated_at=s.updated_at,
            completed_at=s.completed_at,
        )
        for s in subtasks
    ]
    return AgentPlanResponse(
        id=plan.id,
        user_id=plan.user_id,
        goal=plan.goal,
        status=plan.status,
        subtasks=subtask_responses,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        completed_at=plan.completed_at,
    )


@router.post(
    "/agent/plan",
    response_model=AgentPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def agent_create_plan(
    data: AgentPlanCreate,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> AgentPlanResponse:
    """Create an agent execution plan from a user request.

    The planner analyzes the request, selects registered tools, and
    persists an ordered plan. Write steps are flagged for approval.
    """
    result = _agent_orchestrator.create_plan(user_id, data.goal, db=db)
    if result.plan_id == "":
        # No plan (clarification or conversational). Return an empty plan.
        return AgentPlanResponse(
            id="",
            user_id=user_id,
            goal=data.goal,
            status=result.status,
            subtasks=[],
        )
    plan = crud.get_plan(db, user_id, result.plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_to_response(db, user_id, plan)


@router.get("/agent/plans", response_model=list[AgentPlanListResponse])
def agent_list_plans(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    limit: int = 50,
) -> list[AgentPlanListResponse]:
    """List agent plans owned by the current user."""
    plans = crud.list_plans(db, user_id, status=status, limit=limit)
    out = []
    for p in plans:
        subtasks = crud.list_subtasks(db, user_id, p.id)
        completed = sum(1 for s in subtasks if s.status == "completed")
        out.append(
            AgentPlanListResponse(
                id=p.id,
                user_id=p.user_id,
                goal=p.goal,
                status=p.status,
                subtask_count=len(subtasks),
                completed_subtasks=completed,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return out


@router.get("/agent/plans/{plan_id}", response_model=AgentPlanResponse)
def agent_get_plan(
    plan_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> AgentPlanResponse:
    """Get a single agent plan with its subtasks."""
    plan = crud.get_plan(db, user_id, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_to_response(db, user_id, plan)


@router.post("/agent/plans/{plan_id}/execute", response_model=AgentPlanResponse)
def agent_execute_plan(
    plan_id: str = Path(...),
    data: AgentPlanExecuteRequest = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> AgentPlanResponse:
    """Execute (or resume) an agent plan.

    Executes subtasks in dependency order, respecting approval
    requirements. Returns the updated plan state.
    """
    result = _agent_orchestrator.execute_plan(
        user_id, plan_id, auto_execute_readonly=data.auto_execute_readonly, db=db
    )
    if result.plan_id == "":
        return AgentPlanResponse(
            id="",
            user_id=user_id,
            goal="",
            status=result.status,
            subtasks=[],
        )
    plan = crud.get_plan(db, user_id, result.plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_to_response(db, user_id, plan)


@router.post("/agent/plans/{plan_id}/approve", response_model=AgentPlanResponse)
def agent_approve_subtask(
    plan_id: str = Path(...),
    data: AgentApproveRequest = ...,
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> AgentPlanResponse:
    """Approve a pending subtask so it can be executed."""
    result = _agent_orchestrator.approve_subtask(
        user_id, plan_id, data.subtask_id, db=db
    )
    if result.plan_id == "":
        return AgentPlanResponse(
            id="",
            user_id=user_id,
            goal="",
            status=result.status,
            subtasks=[],
        )
    plan = crud.get_plan(db, user_id, result.plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_to_response(db, user_id, plan)


@router.post("/agent/plans/{plan_id}/cancel", response_model=AgentPlanResponse)
def agent_cancel_plan(
    plan_id: str = Path(...),
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> AgentPlanResponse:
    """Cancel a running or pending plan and its subtasks."""
    plan = crud.cancel_plan(db, user_id, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_to_response(db, user_id, plan)


@router.get("/agent/executions", response_model=list[ExecutionHistoryResponse])
def agent_execution_history(
    user_id: str = Depends(current_user_id),
    db: Session = Depends(get_db),
    session_id: Optional[str] = None,
    limit: int = 50,
) -> list[ExecutionHistoryResponse]:
    """Return tool execution history for the current user."""
    records = _executor.get_execution_history(
        user_id, session_id=session_id, limit=limit, db=db
    )
    return [ExecutionHistoryResponse(**r) for r in records]

