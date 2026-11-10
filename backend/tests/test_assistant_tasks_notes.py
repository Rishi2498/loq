"""Personal task and note CRUD tests with ownership enforcement."""

import os
import tempfile

import pytest

import assistant.db as db_module
from assistant.db import get_db, init_db
from assistant import crud
from assistant.schemas import TaskCreate, TaskUpdate, NoteCreate, NoteUpdate


@pytest.fixture
def fresh_db(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", path)
    init_db()
    yield path
    try:
        db_module.get_engine().dispose()
    except Exception:
        pass
    os.unlink(path)

def test_task_crud_and_ownership(fresh_db):
    db = next(get_db())
    try:
        t1 = crud.create_task(
            db, "user1", TaskCreate(title="Task one", status="pending")
        )
        t2 = crud.create_task(
            db, "user1", TaskCreate(title="Task two", status="in_progress")
        )
        crud.create_task(db, "user2", TaskCreate(title="Other user task"))

        # user1 sees only their own tasks.
        tasks = crud.list_tasks(db, "user1")
        assert len(tasks) == 2
        assert {t.id for t in tasks} == {t1.id, t2.id}

        # user2 sees only theirs.
        assert len(crud.list_tasks(db, "user2")) == 1

        # Status filter.
        pending = crud.list_tasks(db, "user1", status="pending")
        assert len(pending) == 1
        assert pending[0].id == t1.id

        # Get / update / delete (owner only).
        got = crud.get_task(db, "user1", t1.id)
        assert got is not None and got.title == "Task one"
        assert crud.get_task(db, "user2", t1.id) is None

        updated = crud.update_task(
            db, "user1", t1.id, TaskUpdate(status="done", title="Task one done")
        )
        assert updated.status == "done"
        assert updated.title == "Task one done"

        assert crud.update_task(db, "user2", t1.id, TaskUpdate(status="done")) is None
        assert crud.delete_task(db, "user2", t1.id) is False
        assert crud.delete_task(db, "user1", t1.id) is True
        assert crud.get_task(db, "user1", t1.id) is None
    finally:
        db.close()


def test_note_crud_and_ownership(fresh_db):
    db = next(get_db())
    try:
        n1 = crud.create_note(
            db, "user1", NoteCreate(title="Note one", content="hello")
        )
        crud.create_note(db, "user2", NoteCreate(title="Other", content="x"))

        notes = crud.list_notes(db, "user1")
        assert len(notes) == 1
        assert notes[0].id == n1.id

        assert len(crud.list_notes(db, "user2")) == 1

        got = crud.get_note(db, "user1", n1.id)
        assert got is not None and got.content == "hello"
        assert crud.get_note(db, "user2", n1.id) is None

        updated = crud.update_note(
            db, "user1", n1.id, NoteUpdate(content="updated content")
        )
        assert updated.content == "updated content"

        assert crud.delete_note(db, "user2", n1.id) is False
        assert crud.delete_note(db, "user1", n1.id) is True
        assert crud.get_note(db, "user1", n1.id) is None
    finally:
        db.close()

