"""Typed personal task tools.

All functions receive ``user_id`` (resolved server-side from the trusted
header) and operate only on the caller's own tasks. Schemas are strict
pydantic models.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from assistant import crud
from assistant.db import get_db


# -----------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------

class TaskCreateInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    due_at: Optional[str] = Field(default=None)
    status: str = Field(default="pending", max_length=20)


class TaskListInput(BaseModel):
    status: Optional[str] = Field(default=None, max_length=20)
    limit: int = Field(default=100, ge=1, le=500)


class TaskGetInput(BaseModel):
    task_id: str


class TaskUpdateInput(BaseModel):
    task_id: str
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    due_at: Optional[str] = Field(default=None)
    status: Optional[str] = Field(default=None, max_length=20)


class TaskDeleteInput(BaseModel):
    task_id: str


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value)


# -----------------------------------------------------------------------
# Tool functions (receive user_id server-side)
# -----------------------------------------------------------------------

def task_create(*, user_id: str, title: str, description: str = "", due_at: Optional[str] = None, status: str = "pending") -> dict:
    db = next(get_db())
    try:
        task = crud.create_task(
            db, user_id,
            type("TC", (), {
                "title": title,
                "description": description,
                "due_at": _parse_dt(due_at),
                "status": status,
            })(),
        )
        return {"id": task.id, "title": task.title, "status": task.status}
    finally:
        db.close()


def task_list(*, user_id: str, status: Optional[str] = None, limit: int = 100) -> dict:
    db = next(get_db())
    try:
        tasks = crud.list_tasks(db, user_id, status=status, limit=limit)
        return {
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "description": t.description,
                    "due_at": t.due_at.isoformat() if t.due_at else None,
                    "status": t.status,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tasks
            ]
        }
    finally:
        db.close()


def task_get(*, user_id: str, task_id: str) -> dict:
    db = next(get_db())
    try:
        task = crud.get_task(db, user_id, task_id)
        if task is None:
            return {"error": "task not found"}
        return {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "due_at": task.due_at.isoformat() if task.due_at else None,
            "status": task.status,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        }
    finally:
        db.close()


def task_update(*, user_id: str, task_id: str, title: Optional[str] = None, description: Optional[str] = None, due_at: Optional[str] = None, status: Optional[str] = None) -> dict:
    db = next(get_db())
    try:
        task = crud.update_task(
            db, user_id, task_id,
            type("TU", (), {
                "title": title,
                "description": description,
                "due_at": _parse_dt(due_at),
                "status": status,
            })(),
        )
        if task is None:
            return {"error": "task not found"}
        return {"id": task.id, "title": task.title, "status": task.status}
    finally:
        db.close()


def task_delete(*, user_id: str, task_id: str) -> dict:
    db = next(get_db())
    try:
        ok = crud.delete_task(db, user_id, task_id)
        return {"deleted": ok}
    finally:
        db.close()


# Resolve forward references for pydantic v2 schema generation.
TaskCreateInput.model_rebuild()
TaskListInput.model_rebuild()
TaskGetInput.model_rebuild()
TaskUpdateInput.model_rebuild()
TaskDeleteInput.model_rebuild()
