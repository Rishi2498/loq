"""M13.5 durable memory proposal review: API + CRUD behaviour.

Covers explicit accept/reject, owner isolation, idempotency, conflict
handling, atomic rollback, secret refusal and the guarantee that no
PersonalMemory exists unless the owner explicitly accepted a proposal.
"""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant import crud, models
from assistant.db import init_db

U1 = {"X-User-Id": "user1"}
U2 = {"X-User-Id": "user2"}
BASE = "/api/assistant/memories/proposals"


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
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def db(fresh_db):
    session = next(db_module.get_db())
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(fresh_db):
    from api.app import app

    return TestClient(app)


def _proposal(db, user_id="user1", content="User's name is Alice.", **extra):
    job, _ = crud.enqueue_memory_extraction_job(
        db,
        user_id=user_id,
        conversation_text=f"User: {content}\nAssistant: noted",
        session_id="s1",
        source_message_id=f"m-{user_id}-{content}",
    )
    items = crud.create_memory_proposal_items(
        db,
        user_id=user_id,
        job_id=job.id,
        proposals=[
            {
                "category": extra.get("category", "profile"),
                "content": content,
                "importance_score": 7,
                "confidence_score": 8,
                "reason": "stated by user",
            }
        ],
    )
    return items[0].id


def _memory_count(db):
    db.expire_all()
    return db.query(models.PersonalMemory).count()


# ---------------------------------------------------------------------------
# Listing, counting, ordering
# ---------------------------------------------------------------------------


def test_list_and_count_are_owner_scoped(client, db):
    p1 = _proposal(db, "user1", "User's name is Alice.")
    _proposal(db, "user2", "User lives in Paris.")

    r = client.get(BASE, headers=U1)
    assert r.status_code == 200
    assert [p["id"] for p in r.json()] == [p1]
    assert "user_id" not in r.json()[0]

    assert client.get(f"{BASE}/count", headers=U1).json() == {"pending": 1}
    assert client.get(f"{BASE}/count", headers=U2).json() == {"pending": 1}
    assert client.get(f"{BASE}/count", headers={"X-User-Id": "nobody"}).json() == {
        "pending": 0
    }


def test_proposals_route_is_not_shadowed_by_memory_id_route(client, db):
    """GET /memories/proposals must not be read as GET /memories/{memory_id}."""
    _proposal(db)
    assert client.get(BASE, headers=U1).status_code == 200

    created = client.post(
        "/api/assistant/memories",
        json={"category": "profile", "content": "A normal memory"},
        headers=U1,
    ).json()
    got = client.get(f"/api/assistant/memories/{created['id']}", headers=U1)
    assert got.status_code == 200


def test_invalid_status_filter_is_rejected(client):
    assert client.get(f"{BASE}?status=bogus", headers=U1).status_code == 400


def test_status_filter_returns_resolved_items(client, db):
    pid = _proposal(db)
    client.post(f"{BASE}/{pid}/reject", headers=U1)
    assert client.get(BASE, headers=U1).json() == []
    rejected = client.get(f"{BASE}?status=rejected", headers=U1).json()
    assert [p["id"] for p in rejected] == [pid]


# ---------------------------------------------------------------------------
# Explicit acceptance
# ---------------------------------------------------------------------------


def test_no_memory_exists_until_user_accepts(client, db):
    _proposal(db)
    assert _memory_count(db) == 0
    assert client.get("/api/assistant/memories", headers=U1).json() == []


def test_accept_creates_exactly_one_memory(client, db):
    pid = _proposal(db)

    r = client.post(f"{BASE}/{pid}/accept", headers=U1)
    assert r.status_code == 200
    body = r.json()
    assert body["changed"] is True
    assert body["proposal"]["status"] == "accepted"
    assert body["proposal"]["accepted_memory_id"] == body["memory"]["id"]
    assert body["memory"]["content"] == "User's name is Alice."
    assert body["memory"]["category"] == "profile"
    assert _memory_count(db) == 1

    listed = client.get("/api/assistant/memories", headers=U1).json()
    assert [m["id"] for m in listed] == [body["memory"]["id"]]


def test_accept_is_idempotent(client, db):
    pid = _proposal(db)
    first = client.post(f"{BASE}/{pid}/accept", headers=U1).json()
    second = client.post(f"{BASE}/{pid}/accept", headers=U1)

    assert second.status_code == 200
    assert second.json()["changed"] is False
    assert second.json()["memory"]["id"] == first["memory"]["id"]
    assert _memory_count(db) == 1


def test_accept_with_edits_stores_the_edited_memory(client, db):
    pid = _proposal(db)
    r = client.post(
        f"{BASE}/{pid}/accept",
        json={"content": "User is called Alicia.", "category": "preferences",
              "importance_score": 9},
        headers=U1,
    )
    assert r.status_code == 200
    memory = r.json()["memory"]
    assert memory["content"] == "User is called Alicia."
    assert memory["category"] == "preferences"
    assert memory["importance_score"] == 9
    # The original suggestion text is preserved on the proposal row.
    assert r.json()["proposal"]["content"] == "User's name is Alice."


def test_accept_rejects_secret_content_and_stays_pending(client, db):
    pid = _proposal(db)
    r = client.post(
        f"{BASE}/{pid}/accept",
        json={"content": "My api_key = sk-leaked1234567890"},
        headers=U1,
    )
    assert r.status_code == 400
    assert _memory_count(db) == 0
    assert client.get(BASE, headers=U1).json()[0]["status"] == "pending"


def test_accept_validates_edits(client, db):
    pid = _proposal(db)
    assert client.post(
        f"{BASE}/{pid}/accept", json={"category": "nonsense"}, headers=U1
    ).status_code == 400
    assert client.post(
        f"{BASE}/{pid}/accept", json={"importance_score": 11}, headers=U1
    ).status_code == 422
    # Unknown fields (e.g. trying to smuggle an owner or status) are refused.
    assert client.post(
        f"{BASE}/{pid}/accept",
        json={"user_id": "user2", "status": "accepted"},
        headers=U1,
    ).status_code == 422
    assert _memory_count(db) == 0


# ---------------------------------------------------------------------------
# Explicit rejection
# ---------------------------------------------------------------------------


def test_reject_creates_no_memory_and_is_idempotent(client, db):
    pid = _proposal(db)

    first = client.post(f"{BASE}/{pid}/reject", headers=U1)
    assert first.status_code == 200
    assert first.json()["changed"] is True
    assert first.json()["proposal"]["status"] == "rejected"
    assert first.json()["memory"] is None

    again = client.post(f"{BASE}/{pid}/reject", headers=U1)
    assert again.status_code == 200
    assert again.json()["changed"] is False
    assert _memory_count(db) == 0


def test_conflicting_resolutions_return_409_and_change_nothing(client, db):
    rejected = _proposal(db, content="User likes tea.")
    accepted = _proposal(db, content="User likes jazz.")

    client.post(f"{BASE}/{rejected}/reject", headers=U1)
    client.post(f"{BASE}/{accepted}/accept", headers=U1)

    assert client.post(f"{BASE}/{rejected}/accept", headers=U1).status_code == 409
    assert client.post(f"{BASE}/{accepted}/reject", headers=U1).status_code == 409
    # Only the one accepted proposal ever produced a memory.
    assert _memory_count(db) == 1


# ---------------------------------------------------------------------------
# Owner isolation
# ---------------------------------------------------------------------------


def test_other_owner_cannot_resolve_or_see_a_proposal(client, db):
    pid = _proposal(db, "user1")

    assert client.post(f"{BASE}/{pid}/accept", headers=U2).status_code == 404
    assert client.post(f"{BASE}/{pid}/reject", headers=U2).status_code == 404
    assert client.get(BASE, headers=U2).json() == []

    # Untouched for the real owner, and nothing was stored for anyone.
    assert client.get(BASE, headers=U1).json()[0]["status"] == "pending"
    assert _memory_count(db) == 0


def test_unknown_proposal_is_404(client):
    assert client.post(f"{BASE}/does-not-exist/accept", headers=U1).status_code == 404
    assert client.post(f"{BASE}/does-not-exist/reject", headers=U1).status_code == 404


def test_accepted_memory_belongs_to_the_accepting_owner(client, db):
    pid = _proposal(db, "user1")
    client.post(f"{BASE}/{pid}/accept", headers=U1)

    assert client.get("/api/assistant/memories", headers=U2).json() == []
    db.expire_all()
    assert db.query(models.PersonalMemory).one().user_id == "user1"


# ---------------------------------------------------------------------------
# Atomicity
# ---------------------------------------------------------------------------


def test_failed_memory_creation_rolls_the_proposal_back_to_pending(db, monkeypatch):
    pid = _proposal(db)

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(crud, "create_memory", boom)
    with pytest.raises(RuntimeError):
        crud.resolve_memory_proposal(db, "user1", pid, "accept")

    db.expire_all()
    item = crud.get_memory_proposal_item(db, "user1", pid)
    assert item.status == "pending"
    assert item.accepted_memory_id is None
    assert item.resolved_at is None
    assert db.query(models.PersonalMemory).count() == 0


def test_resolve_rejects_unknown_action(db):
    pid = _proposal(db)
    with pytest.raises(crud.ProposalInvalid):
        crud.resolve_memory_proposal(db, "user1", pid, "delete")


def test_replay_after_another_session_resolved_it_is_idempotent(db):
    pid = _proposal(db)

    other = next(db_module.get_db())
    try:
        crud.resolve_memory_proposal(other, "user1", pid, "accept")
    finally:
        other.close()

    item, memory, changed = crud.resolve_memory_proposal(db, "user1", pid, "accept")
    assert changed is False
    assert item.status == "accepted"
    assert memory is not None
    assert db.query(models.PersonalMemory).count() == 1


def test_lost_race_reports_the_winners_outcome(db, monkeypatch):
    """The winner commits BETWEEN our read (still 'pending') and our guarded
    UPDATE. The UPDATE must match zero rows and we must report the winner's
    outcome instead of creating a second memory."""
    pid = _proposal(db)
    real_get = crud.get_memory_proposal_item
    state = {"first": True}

    def racing_get(session, user_id, proposal_id):
        item = real_get(session, user_id, proposal_id)
        if state["first"]:
            state["first"] = False
            assert item.status == "pending"  # our (soon stale) view
            other = next(db_module.get_db())
            try:
                crud.resolve_memory_proposal(other, user_id, proposal_id, "accept")
            finally:
                other.close()
        return item

    monkeypatch.setattr(crud, "get_memory_proposal_item", racing_get)

    item, memory, changed = crud.resolve_memory_proposal(db, "user1", pid, "accept")

    assert changed is False
    assert item.status == "accepted"
    assert memory is not None and memory.id == item.accepted_memory_id
    assert db.query(models.PersonalMemory).count() == 1


def test_lost_race_against_the_opposite_action_is_a_conflict(db, monkeypatch):
    pid = _proposal(db)
    real_get = crud.get_memory_proposal_item
    state = {"first": True}

    def racing_get(session, user_id, proposal_id):
        item = real_get(session, user_id, proposal_id)
        if state["first"]:
            state["first"] = False
            assert item.status == "pending"
            other = next(db_module.get_db())
            try:
                crud.resolve_memory_proposal(other, user_id, proposal_id, "reject")
            finally:
                other.close()
        return item

    monkeypatch.setattr(crud, "get_memory_proposal_item", racing_get)

    with pytest.raises(crud.ProposalConflict):
        crud.resolve_memory_proposal(db, "user1", pid, "accept")
    assert db.query(models.PersonalMemory).count() == 0
