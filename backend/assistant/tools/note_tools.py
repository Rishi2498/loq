"""Typed personal note tools.

All functions receive ``user_id`` (resolved server-side from the trusted
header) and operate only on the caller's own notes. Schemas are strict
pydantic models.
"""

from typing import Optional

from pydantic import BaseModel, Field

from assistant import crud
from assistant.db import get_db


# -----------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------

class NoteCreateInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(default="", max_length=100000)


class NoteListInput(BaseModel):
    limit: int = Field(default=100, ge=1, le=500)


class NoteGetInput(BaseModel):
    note_id: str


class NoteUpdateInput(BaseModel):
    note_id: str
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, max_length=100000)


class NoteDeleteInput(BaseModel):
    note_id: str


# -----------------------------------------------------------------------
# Tool functions (receive user_id server-side)
# -----------------------------------------------------------------------

def note_create(*, user_id: str, title: str, content: str = "") -> dict:
    db = next(get_db())
    try:
        note = crud.create_note(
            db, user_id,
            type("NC", (), {"title": title, "content": content})(),
        )
        return {"id": note.id, "title": note.title}
    finally:
        db.close()


def note_list(*, user_id: str, limit: int = 100) -> dict:
    db = next(get_db())
    try:
        notes = crud.list_notes(db, user_id, limit=limit)
        return {
            "notes": [
                {
                    "id": n.id,
                    "title": n.title,
                    "content": n.content,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                    "updated_at": n.updated_at.isoformat() if n.updated_at else None,
                }
                for n in notes
            ]
        }
    finally:
        db.close()


def note_get(*, user_id: str, note_id: str) -> dict:
    db = next(get_db())
    try:
        note = crud.get_note(db, user_id, note_id)
        if note is None:
            return {"error": "note not found"}
        return {
            "id": note.id,
            "title": note.title,
            "content": note.content,
            "created_at": note.created_at.isoformat() if note.created_at else None,
            "updated_at": note.updated_at.isoformat() if note.updated_at else None,
        }
    finally:
        db.close()


def note_update(*, user_id: str, note_id: str, title: Optional[str] = None, content: Optional[str] = None) -> dict:
    db = next(get_db())
    try:
        note = crud.update_note(
            db, user_id, note_id,
            type("NU", (), {"title": title, "content": content})(),
        )
        if note is None:
            return {"error": "note not found"}
        return {"id": note.id, "title": note.title}
    finally:
        db.close()


def note_delete(*, user_id: str, note_id: str) -> dict:
    db = next(get_db())
    try:
        ok = crud.delete_note(db, user_id, note_id)
        return {"deleted": ok}
    finally:
        db.close()


# Resolve forward references for pydantic v2 schema generation.
NoteCreateInput.model_rebuild()
NoteListInput.model_rebuild()
NoteGetInput.model_rebuild()
NoteUpdateInput.model_rebuild()
NoteDeleteInput.model_rebuild()
