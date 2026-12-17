"""CRUD operations for personal tasks and notes.

Every operation is scoped by ``user_id`` to enforce ownership boundaries.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from assistant import models
from assistant.schemas import NoteCreate, NoteUpdate, TaskCreate, TaskUpdate


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

def create_task(db: Session, user_id: str, data: TaskCreate) -> models.PersonalTask:
    task = models.PersonalTask(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        description=data.description,
        due_at=data.due_at,
        status=data.status,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_task(db: Session, user_id: str, task_id: str) -> Optional[models.PersonalTask]:
    return (
        db.query(models.PersonalTask)
        .filter(models.PersonalTask.id == task_id, models.PersonalTask.user_id == user_id)
        .first()
    )


def list_tasks(
    db: Session, user_id: str, status: Optional[str] = None, limit: int = 100
) -> list[models.PersonalTask]:
    query = db.query(models.PersonalTask).filter(models.PersonalTask.user_id == user_id)
    if status:
        query = query.filter(models.PersonalTask.status == status)
    return query.order_by(models.PersonalTask.created_at.desc()).limit(limit).all()


def update_task(
    db: Session, user_id: str, task_id: str, data: TaskUpdate
) -> Optional[models.PersonalTask]:
    task = get_task(db, user_id, task_id)
    if task is None:
        return None
    if data.title is not None:
        task.title = data.title
    if data.description is not None:
        task.description = data.description
    if data.due_at is not None:
        task.due_at = data.due_at
    if data.status is not None:
        task.status = data.status
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: str, task_id: str) -> bool:
    task = get_task(db, user_id, task_id)
    if task is None:
        return False
    db.delete(task)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def create_note(db: Session, user_id: str, data: NoteCreate) -> models.PersonalNote:
    note = models.PersonalNote(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        content=data.content,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def get_note(db: Session, user_id: str, note_id: str) -> Optional[models.PersonalNote]:
    return (
        db.query(models.PersonalNote)
        .filter(models.PersonalNote.id == note_id, models.PersonalNote.user_id == user_id)
        .first()
    )


def list_notes(
    db: Session, user_id: str, limit: int = 100
) -> list[models.PersonalNote]:
    return (
        db.query(models.PersonalNote)
        .filter(models.PersonalNote.user_id == user_id)
        .order_by(models.PersonalNote.updated_at.desc())
        .limit(limit)
        .all()
    )


def update_note(
    db: Session, user_id: str, note_id: str, data: NoteUpdate
) -> Optional[models.PersonalNote]:
    note = get_note(db, user_id, note_id)
    if note is None:
        return None
    if data.title is not None:
        note.title = data.title
    if data.content is not None:
        note.content = data.content
    note.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user_id: str, note_id: str) -> bool:
    note = get_note(db, user_id, note_id)
    if note is None:
        return False
    db.delete(note)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Personal long-term memory
# ---------------------------------------------------------------------------

VALID_MEMORY_CATEGORIES = {
    "profile",
    "preferences",
    "projects",
    "goals",
    "instructions",
    "important_fact",
}


def create_memory(
    db: Session, user_id: str, data, commit: bool = True
) -> models.PersonalMemory:
    category = data.category if data.category in VALID_MEMORY_CATEGORIES else "important_fact"
    memory = models.PersonalMemory(
        id=uuid4().hex,
        user_id=user_id,
        category=category,
        content=getattr(data, "content", "") or "",
        source_reference=getattr(data, "source_reference", None),
        importance_score=getattr(data, "importance_score", 5),
        confidence_score=getattr(data, "confidence_score", 5),
    )
    db.add(memory)
    if not commit:
        db.flush()
        return memory
    db.commit()
    db.refresh(memory)
    return memory


def get_memory(db: Session, user_id: str, memory_id: str) -> Optional[models.PersonalMemory]:
    return (
        db.query(models.PersonalMemory)
        .filter(
            models.PersonalMemory.id == memory_id,
            models.PersonalMemory.user_id == user_id,
            models.PersonalMemory.is_deleted == 0,
        )
        .first()
    )


def list_memories(
    db: Session,
    user_id: str,
    category: Optional[str] = None,
    active_only: bool = True,
    limit: int = 100,
) -> list[models.PersonalMemory]:
    query = db.query(models.PersonalMemory).filter(
        models.PersonalMemory.user_id == user_id,
        models.PersonalMemory.is_deleted == 0,
    )
    if active_only:
        query = query.filter(models.PersonalMemory.is_active == 1)
    if category:
        query = query.filter(models.PersonalMemory.category == category)
    return (
        query.order_by(models.PersonalMemory.importance_score.desc(), models.PersonalMemory.updated_at.desc())
        .limit(limit)
        .all()
    )


def update_memory(
    db: Session, user_id: str, memory_id: str, data
) -> Optional[models.PersonalMemory]:
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return None
    if getattr(data, "category", None) is not None:
        memory.category = data.category if data.category in VALID_MEMORY_CATEGORIES else memory.category
    if getattr(data, "content", None) is not None:
        memory.content = data.content
    if getattr(data, "source_reference", None) is not None:
        memory.source_reference = data.source_reference
    if getattr(data, "importance_score", None) is not None:
        memory.importance_score = data.importance_score
    if getattr(data, "confidence_score", None) is not None:
        memory.confidence_score = data.confidence_score
    if getattr(data, "is_active", None) is not None:
        memory.is_active = 1 if data.is_active else 0
    memory.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(memory)
    return memory


def delete_memory(db: Session, user_id: str, memory_id: str) -> bool:
    """Soft-delete a memory: mark is_deleted=1 and is_active=0."""
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return False
    memory.is_deleted = 1
    memory.is_active = 0
    memory.updated_at = datetime.now(timezone.utc)
    db.commit()
    return True


def search_memories(
    db: Session,
    user_id: str,
    query: str,
    category: Optional[str] = None,
    limit: int = 10,
) -> list[models.PersonalMemory]:
    """Simple keyword-based search over memory content (owner-scoped).

    Uses case-insensitive LIKE matching on content. Results are ranked
    by importance score and recency, not semantic similarity.
    """
    like_pattern = f"%{query}%"
    q = db.query(models.PersonalMemory).filter(
        models.PersonalMemory.user_id == user_id,
        models.PersonalMemory.is_deleted == 0,
        models.PersonalMemory.is_active == 1,
        models.PersonalMemory.content.ilike(like_pattern),
    )
    if category:
        q = q.filter(models.PersonalMemory.category == category)
    return q.order_by(
        models.PersonalMemory.importance_score.desc(),
        models.PersonalMemory.updated_at.desc(),
    ).limit(limit).all()


def record_memory_access(db: Session, user_id: str, memory_id: str) -> bool:
    """Update last_accessed_at for a memory (owner-scoped)."""
    memory = get_memory(db, user_id, memory_id)
    if memory is None:
        return False
    memory.last_accessed_at = datetime.now(timezone.utc)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------

def create_reminder(db: Session, user_id: str, data) -> models.PersonalReminder:
    reminder = models.PersonalReminder(
        id=uuid4().hex,
        user_id=user_id,
        title=data.title,
        due_at=data.due_at,
        timezone=data.timezone,
        related_task_id=data.related_task_id,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


def get_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    return (
        db.query(models.PersonalReminder)
        .filter(
            models.PersonalReminder.id == reminder_id,
            models.PersonalReminder.user_id == user_id,
        )
        .first()
    )


def list_reminders(
    db: Session, user_id: str, status: Optional[str] = None, limit: int = 100
) -> list[models.PersonalReminder]:
    query = db.query(models.PersonalReminder).filter(
        models.PersonalReminder.user_id == user_id
    )
    if status:
        query = query.filter(models.PersonalReminder.status == status)
    return query.order_by(models.PersonalReminder.due_at.asc()).limit(limit).all()


def complete_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    reminder.status = "completed"
    reminder.completed_at = datetime.now(timezone.utc)
    reminder.updated_at = reminder.completed_at
    db.commit()
    db.refresh(reminder)
    return reminder


def snooze_reminder(
    db: Session, user_id: str, reminder_id: str, minutes: int
) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    now = datetime.now(timezone.utc)
    reminder.status = "snoozed"
    reminder.due_at = now + timedelta(minutes=minutes)
    # New due cycle: the old notification must not suppress the new one.
    reminder.last_notified_at = None
    reminder.updated_at = now
    db.commit()
    db.refresh(reminder)
    return reminder


def cancel_reminder(db: Session, user_id: str, reminder_id: str) -> Optional[models.PersonalReminder]:
    reminder = get_reminder(db, user_id, reminder_id)
    if reminder is None:
        return None
    reminder.status = "cancelled"
    reminder.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(reminder)
    return reminder


# ---------------------------------------------------------------------------
# In-app notifications
# ---------------------------------------------------------------------------

def create_notification(
    db: Session,
    user_id: str,
    *,
    title: str,
    body: str = "",
    type: str = "reminder_due",
    reminder_id: Optional[str] = None,
    due_at: Optional[datetime] = None,
) -> Optional[models.Notification]:
    """Insert one notification row.

    Returns ``None`` (no error) when the (reminder_id, due_at) cycle was
    already delivered — the unique constraint guarantees duplicates are
    impossible even across restarts and concurrent scheduler workers.
    """
    existing = None
    if reminder_id is not None:
        existing = (
            db.query(models.Notification)
            .filter(
                models.Notification.reminder_id == reminder_id,
                models.Notification.due_at == due_at,
            )
            .first()
        )
    if existing is not None:
        return None
    notification = models.Notification(
        id=uuid4().hex,
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        reminder_id=reminder_id,
        due_at=due_at,
    )
    db.add(notification)
    return notification


def list_notifications(
    db: Session, user_id: str, unread_only: bool = False, limit: int = 50
) -> list[models.Notification]:
    query = db.query(models.Notification).filter(
        models.Notification.user_id == user_id
    )
    if unread_only:
        query = query.filter(models.Notification.read_at.is_(None))
    return query.order_by(models.Notification.created_at.desc()).limit(limit).all()


def mark_notification_read(
    db: Session, user_id: str, notification_id: str
) -> Optional[models.Notification]:
    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == notification_id,
            models.Notification.user_id == user_id,
        )
        .first()
    )
    if notification is None:
        return None
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification


# ---------------------------------------------------------------------------
# Agent plans (Phase 5)
# ---------------------------------------------------------------------------

def create_plan(
    db: Session, user_id: str, goal: str
) -> models.AgentPlan:
    """Create a new agent plan owned by ``user_id``."""
    plan = models.AgentPlan(
        user_id=user_id,
        goal=goal,
        status="pending",
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


def get_plan(
    db: Session, user_id: str, plan_id: str
) -> Optional[models.AgentPlan]:
    """Return a plan owned by ``user_id`` or ``None``."""
    return (
        db.query(models.AgentPlan)
        .filter(models.AgentPlan.id == plan_id, models.AgentPlan.user_id == user_id)
        .first()
    )


def list_plans(
    db: Session,
    user_id: str,
    status: Optional[str] = None,
    limit: int = 50,
) -> list[models.AgentPlan]:
    """List plans owned by ``user_id``, optionally filtered by status."""
    query = db.query(models.AgentPlan).filter(
        models.AgentPlan.user_id == user_id
    )
    if status:
        query = query.filter(models.AgentPlan.status == status)
    return query.order_by(models.AgentPlan.created_at.desc()).limit(limit).all()


def update_plan_status(
    db: Session,
    user_id: str,
    plan_id: str,
    status: str,
) -> Optional[models.AgentPlan]:
    """Update a plan's status (owner-scoped)."""
    plan = get_plan(db, user_id, plan_id)
    if plan is None:
        return None
    plan.status = status
    if status in ("completed", "failed", "cancelled"):
        plan.completed_at = datetime.now(timezone.utc)
    plan.updated_at = plan.completed_at or datetime.now(timezone.utc)
    db.commit()
    db.refresh(plan)
    return plan


def cancel_plan(
    db: Session, user_id: str, plan_id: str
) -> Optional[models.AgentPlan]:
    """Cancel a plan and its pending/running subtasks (owner-scoped)."""
    plan = get_plan(db, user_id, plan_id)
    if plan is None:
        return None
    plan.status = "cancelled"
    plan.completed_at = datetime.now(timezone.utc)
    plan.updated_at = plan.completed_at
    now = plan.completed_at
    for subtask in plan.subtasks:
        if subtask.status in ("pending", "ready", "running", "waiting_for_approval"):
            subtask.status = "skipped"
            subtask.completed_at = now
            subtask.updated_at = now
    db.commit()
    db.refresh(plan)
    return plan


def create_subtask(
    db: Session,
    user_id: str,
    plan_id: str,
    step_order: int,
    description: str,
    tool: Optional[str] = None,
    depends_on: Optional[list[str]] = None,
    input: Optional[dict] = None,
) -> Optional[models.AgentSubtask]:
    """Create a subtask within a plan owned by ``user_id``."""
    plan = get_plan(db, user_id, plan_id)
    if plan is None:
        return None
    subtask = models.AgentSubtask(
        plan_id=plan_id,
        step_order=step_order,
        description=description,
        tool=tool,
        depends_on=json.dumps(depends_on or []),
        status="pending",
        input=json.dumps(input or {}),
    )
    db.add(subtask)
    db.commit()
    db.refresh(subtask)
    return subtask


def get_subtask(
    db: Session, user_id: str, subtask_id: str
) -> Optional[models.AgentSubtask]:
    """Return a subtask belonging to a plan owned by ``user_id``."""
    return (
        db.query(models.AgentSubtask)
        .join(models.AgentPlan, models.AgentSubtask.plan_id == models.AgentPlan.id)
        .filter(
            models.AgentSubtask.id == subtask_id,
            models.AgentPlan.user_id == user_id,
        )
        .first()
    )


def update_subtask_status(
    db: Session,
    user_id: str,
    subtask_id: str,
    status: str,
    output: Optional[dict] = None,
    error: Optional[str] = None,
) -> Optional[models.AgentSubtask]:
    """Update a subtask's status and optional output/error (owner-scoped)."""
    subtask = get_subtask(db, user_id, subtask_id)
    if subtask is None:
        return None
    subtask.status = status
    if output is not None:
        subtask.output = json.dumps(output)
    if error is not None:
        subtask.error = error
    if status in ("completed", "failed", "skipped", "cancelled"):
        subtask.completed_at = datetime.now(timezone.utc)
    subtask.updated_at = subtask.completed_at or datetime.now(timezone.utc)
    db.commit()
    db.refresh(subtask)
    return subtask


def increment_subtask_retry(
    db: Session, user_id: str, subtask_id: str
) -> Optional[models.AgentSubtask]:
    """Increment a subtask's retry count (owner-scoped)."""
    subtask = get_subtask(db, user_id, subtask_id)
    if subtask is None:
        return None
    subtask.retry_count = (subtask.retry_count or 0) + 1
    subtask.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(subtask)
    return subtask


def list_subtasks(
    db: Session, user_id: str, plan_id: str
) -> list[models.AgentSubtask]:
    """List subtasks of a plan owned by ``user_id``, ordered by step."""
    plan = get_plan(db, user_id, plan_id)
    if plan is None:
        return []
    return list(plan.subtasks)


# ---------------------------------------------------------------------------
# Memory extraction jobs / proposals (M13.5)
# ---------------------------------------------------------------------------

MEMORY_EXTRACTION_JOB_STATUSES = {
    "pending",
    "running",
    "done",
    "failed",
    "dead",
    "skipped",
}
MEMORY_PROPOSAL_STATUSES = {"pending", "accepted", "rejected"}


def _normalize_memory_text(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def memory_extraction_request_key(
    *,
    user_id: str,
    source_message_id: Optional[str],
    conversation_text: str,
) -> str:
    """Deterministic idempotency key for an extraction request.

    Uses normalized text + stable identifiers; does not log content.
    """
    basis = "|".join(
        [
            user_id or "",
            source_message_id or "",
            _normalize_memory_text(conversation_text),
        ]
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def memory_proposal_content_hash(*, category: str, content: str) -> str:
    category_norm = (category or "important_fact").strip().lower()
    return hashlib.sha256(
        f"{category_norm}|{_normalize_memory_text(content)}".encode("utf-8")
    ).hexdigest()


def get_memory_extraction_job(
    db: Session, user_id: str, job_id: str
) -> Optional[models.MemoryExtractionJob]:
    return (
        db.query(models.MemoryExtractionJob)
        .filter(
            models.MemoryExtractionJob.id == job_id,
            models.MemoryExtractionJob.user_id == user_id,
        )
        .first()
    )


def get_memory_extraction_job_by_request_key(
    db: Session, user_id: str, request_key: str
) -> Optional[models.MemoryExtractionJob]:
    return (
        db.query(models.MemoryExtractionJob)
        .filter(
            models.MemoryExtractionJob.user_id == user_id,
            models.MemoryExtractionJob.request_key == request_key,
        )
        .first()
    )


def enqueue_memory_extraction_job(
    db: Session,
    *,
    user_id: str,
    conversation_text: str,
    session_id: Optional[str] = None,
    source_message_id: Optional[str] = None,
    request_key: Optional[str] = None,
    commit: bool = True,
) -> tuple[models.MemoryExtractionJob, bool]:
    """Create or return an owner-scoped extraction job.

    Returns ``(job, created)``. When ``commit=False`` the row is only
    flushed so callers can participate in an outer transaction.
    """
    # Secrets are redacted BEFORE the snapshot is stored: the job row is
    # durable, so a raw password/API key must never be written to it.
    # (Imported lazily: extraction imports this module.)
    from assistant.memory.extraction import redact_secret_text

    text = redact_secret_text((conversation_text or "").strip()).strip()
    if not text:
        raise ValueError("conversation_text is required")
    key = request_key or memory_extraction_request_key(
        user_id=user_id,
        source_message_id=source_message_id,
        conversation_text=text,
    )
    existing = get_memory_extraction_job_by_request_key(db, user_id, key)
    if existing is not None:
        return existing, False

    job = models.MemoryExtractionJob(
        id=uuid4().hex,
        user_id=user_id,
        session_id=session_id,
        source_message_id=source_message_id,
        request_key=key,
        conversation_text=text,
        status="pending",
        attempts=0,
        max_attempts=3,
        next_run_at=datetime.now(timezone.utc),
    )
    db.add(job)
    try:
        if commit:
            db.commit()
        else:
            # Savepoint prevents a uniqueness race from rolling back caller work.
            nested = db.begin_nested()
            try:
                db.flush()
                nested.commit()
            except IntegrityError:
                nested.rollback()
                existing = get_memory_extraction_job_by_request_key(db, user_id, key)
                if existing is None:
                    raise
                return existing, False
            return job, True
    except IntegrityError:
        db.rollback()
        existing = get_memory_extraction_job_by_request_key(db, user_id, key)
        if existing is None:
            raise
        return existing, False

    db.refresh(job)
    return job, True


def create_memory_proposal_items(
    db: Session,
    *,
    user_id: str,
    job_id: str,
    proposals: list[dict],
    session_id: Optional[str] = None,
    source_message_id: Optional[str] = None,
    commit: bool = True,
) -> list[models.MemoryProposalItem]:
    """Persist pending proposal rows for an owner-scoped job.

    Never creates :class:`PersonalMemory`. Dedupes by (job_id, content_hash).
    """
    job = get_memory_extraction_job(db, user_id, job_id)
    if job is None:
        raise ValueError("Memory extraction job not found")

    created: list[models.MemoryProposalItem] = []
    seen_hashes: set[str] = set()
    for proposal in proposals:
        content = str(proposal.get("content") or "").strip()
        if not content:
            continue
        category = str(proposal.get("category") or "important_fact")
        if category not in VALID_MEMORY_CATEGORIES:
            category = "important_fact"
        content_hash = memory_proposal_content_hash(category=category, content=content)
        if content_hash in seen_hashes:
            continue
        seen_hashes.add(content_hash)
        existing = (
            db.query(models.MemoryProposalItem)
            .filter(
                models.MemoryProposalItem.job_id == job.id,
                models.MemoryProposalItem.content_hash == content_hash,
            )
            .first()
        )
        if existing is not None:
            if existing.user_id != user_id:
                continue
            created.append(existing)
            continue
        item = models.MemoryProposalItem(
            id=uuid4().hex,
            user_id=user_id,
            job_id=job.id,
            session_id=session_id or job.session_id,
            source_message_id=source_message_id or job.source_message_id,
            category=category,
            content=content,
            source_reference=proposal.get("source_reference") or job.source_message_id,
            importance_score=int(proposal.get("importance_score") or 5),
            confidence_score=int(proposal.get("confidence_score") or 5),
            reason=proposal.get("reason"),
            content_hash=content_hash,
            status="pending",
        )
        db.add(item)
        created.append(item)

    if commit:
        db.commit()
        for item in created:
            db.refresh(item)
    else:
        db.flush()
    return created


def list_memory_proposal_items(
    db: Session,
    user_id: str,
    *,
    status: Optional[str] = None,
    job_id: Optional[str] = None,
    limit: int = 50,
) -> list[models.MemoryProposalItem]:
    query = db.query(models.MemoryProposalItem).filter(
        models.MemoryProposalItem.user_id == user_id,
    )
    if status:
        query = query.filter(models.MemoryProposalItem.status == status)
    if job_id:
        query = query.filter(models.MemoryProposalItem.job_id == job_id)
    return (
        query.order_by(models.MemoryProposalItem.created_at.desc())
        .limit(limit)
        .all()
    )


def get_memory_proposal_item(
    db: Session, user_id: str, proposal_id: str
) -> Optional[models.MemoryProposalItem]:
    return (
        db.query(models.MemoryProposalItem)
        .filter(
            models.MemoryProposalItem.id == proposal_id,
            models.MemoryProposalItem.user_id == user_id,
        )
        .first()
    )




# ---------------------------------------------------------------------------
# Durable memory proposal review (M13.5)
# ---------------------------------------------------------------------------


class ProposalConflict(Exception):
    """The proposal was already resolved the other way (accept vs reject)."""


class ProposalInvalid(ValueError):
    """The review request is not acceptable (bad edits, secret content)."""


def count_memory_proposal_items(
    db: Session, user_id: str, *, status: Optional[str] = "pending"
) -> int:
    query = db.query(models.MemoryProposalItem).filter(
        models.MemoryProposalItem.user_id == user_id,
    )
    if status:
        query = query.filter(models.MemoryProposalItem.status == status)
    return query.count()


def resolve_memory_proposal(
    db: Session,
    user_id: str,
    proposal_id: str,
    action: str,
    *,
    edits: Optional[dict] = None,
) -> tuple[models.MemoryProposalItem, Optional[models.PersonalMemory], bool]:
    """Explicitly accept or reject one owner-scoped memory proposal.

    Returns ``(proposal, memory, changed)``. ``memory`` is only set for an
    accepted proposal. ``changed`` is False when the proposal had already
    been resolved the same way (idempotent replay: no second memory).

    * Raises ``LookupError`` when the proposal does not exist for this owner
      (another owner's proposal is indistinguishable from a missing one).
    * Raises ``ProposalConflict`` when it was resolved the opposite way.
    * Raises ``ProposalInvalid`` for bad edits or secret content; the
      proposal stays pending.

    The pending -> accepted/rejected transition is a guarded UPDATE, so two
    concurrent requests cannot both win. For accept, the PersonalMemory row,
    ``accepted_memory_id`` and the status change commit together or not at
    all. A PersonalMemory is NEVER created without this explicit call.
    """
    if action not in ("accept", "reject"):
        raise ProposalInvalid("action must be 'accept' or 'reject'")

    target = "accepted" if action == "accept" else "rejected"
    item = get_memory_proposal_item(db, user_id, proposal_id)
    if item is None:
        raise LookupError("Memory proposal not found")

    def _settled(row):
        memory = None
        if row.status == "accepted" and row.accepted_memory_id:
            memory = get_memory(db, user_id, row.accepted_memory_id)
        return row, memory, False

    if item.status == target:
        return _settled(item)
    if item.status != "pending":
        raise ProposalConflict(f"Proposal already {item.status}")

    memory_data = None
    if action == "accept":
        from assistant.memory.extraction import contains_secret

        edits = edits or {}
        content = str(edits.get("content") or item.content or "").strip()
        category = edits.get("category") or item.category or "important_fact"
        importance = edits.get("importance_score") or item.importance_score or 5
        confidence = edits.get("confidence_score") or item.confidence_score or 5
        if not content or len(content) > 10000:
            raise ProposalInvalid("Memory content must be 1-10000 characters")
        if category not in VALID_MEMORY_CATEGORIES:
            raise ProposalInvalid("Unknown memory category")
        if not (1 <= int(importance) <= 10 and 1 <= int(confidence) <= 10):
            raise ProposalInvalid("Scores must be between 1 and 10")
        if contains_secret(content):
            raise ProposalInvalid(
                "Memory content contains a secret and cannot be stored."
            )
        memory_data = type(
            "MemoryData",
            (),
            {
                "category": category,
                "content": content,
                "source_reference": item.source_reference,
                "importance_score": int(importance),
                "confidence_score": int(confidence),
            },
        )()

    now = datetime.now(timezone.utc)
    claimed = (
        db.query(models.MemoryProposalItem)
        .filter(
            models.MemoryProposalItem.id == item.id,
            models.MemoryProposalItem.user_id == user_id,
            models.MemoryProposalItem.status == "pending",
        )
        .update(
            {"status": target, "resolved_at": now, "updated_at": now},
            synchronize_session=False,
        )
    )
    if not claimed:
        # Lost a race: another request resolved it first. Re-read and
        # report that outcome instead of acting twice.
        db.rollback()
        db.expire_all()
        item = get_memory_proposal_item(db, user_id, proposal_id)
        if item is None:
            raise LookupError("Memory proposal not found")
        if item.status == target:
            return _settled(item)
        raise ProposalConflict(f"Proposal already {item.status}")

    memory = None
    try:
        if memory_data is not None:
            memory = create_memory(db, user_id, memory_data, commit=False)
            db.query(models.MemoryProposalItem).filter(
                models.MemoryProposalItem.id == item.id,
                models.MemoryProposalItem.user_id == user_id,
            ).update(
                {"accepted_memory_id": memory.id}, synchronize_session=False
            )
        db.commit()
    except Exception:
        db.rollback()  # proposal returns to 'pending'; no memory is left behind
        raise

    db.expire_all()
    item = get_memory_proposal_item(db, user_id, proposal_id)
    if memory is not None:
        memory = get_memory(db, user_id, memory.id)
    return item, memory, True
