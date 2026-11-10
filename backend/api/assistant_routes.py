"""FastAPI routes for the Personal Assistant Mode.

Mounted under ``/api/assistant``. Developer Mode routes under ``/api``
are unchanged.

All mutating endpoints resolve the owner identity from the trusted
``X-User-Id`` header (see ``assistant.security.current_user_id``), never
from the request body.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from assistant import conversation as convo_crud
from assistant import crud
from assistant.db import get_db
from assistant.memory.extraction import MemoryExtractionService, contains_secret
from assistant.memory.retrieval import MemoryRetrievalService
from assistant.models import PersonalMemory, ToolExecution
from assistant.orchestrator import AssistantOrchestrator
from assistant.schemas import (
    ChatRequest, ChatResponse, TaskCreate, TaskResponse, TaskUpdate,
    NoteCreate, NoteResponse, NoteUpdate, SessionCreate, SessionResponse,
    MessageCreate, MessageResponse, ToolExecuteRequest, ToolExecuteResponse,
    AssistantHealth,
    MemoryCreate, MemoryUpdate, MemoryResponse, MemorySearchRequest,
    MemoryExtractionResponse, MemoryReviewRequest,
)
from assistant.security import current_user_id
from assistant.tools import registry as tool_registry

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])

_orchestrator = AssistantOrchestrator()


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
    user_id: str = Depends(current_user_id),
) -> ToolExecuteResponse:
    """Execute a registered tool with strict input validation.

    ``approved`` is a query parameter set only by the approval endpoint
    (or a trusted client). It is never derived from the request body.
    """
    result = tool_registry.execute(
        user_id=user_id, name=name, arguments=data.arguments, approved=approved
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

