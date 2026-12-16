"""Migration tests for memproposal_notify_dedup.

Verifies:
  - Upgrade deduplicates existing unread memory_proposals notifications
  - All notification rows are preserved (none deleted)
  - Exactly one unread notification per user remains after upgrade
  - The partial unique index is enforced (duplicate insert fails)
  - Downgrade removes the index without deleting rows
"""

import os
import tempfile

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from assistant.db import Base
from assistant import models  # noqa: F401  (registers models with Base.metadata)


@pytest.fixture
def alembic_cfg(tmp_path):
    """Create an Alembic config pointing to a temporary SQLite database."""
    db_path = str(tmp_path / "test_assistant.sqlite")
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


def _engine(cfg):
    url = cfg.get_main_option("sqlalchemy.url")
    return create_engine(url)


def _count_unread(engine, user_id):
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT COUNT(*) FROM assistant_notifications "
                "WHERE user_id = :uid AND type = 'memory_proposals' AND read_at IS NULL"
            ),
            {"uid": user_id},
        )
        return result.scalar()


def _count_all(engine, user_id):
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT COUNT(*) FROM assistant_notifications "
                "WHERE user_id = :uid AND type = 'memory_proposals'"
            ),
            {"uid": user_id},
        )
        return result.scalar()


def _insert_notification(engine, user_id, created_at, read_at=None):
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO assistant_notifications "
                "(id, user_id, type, title, body, read_at, created_at) "
                "VALUES (:id, :uid, 'memory_proposals', :title, :body, :read_at, :created_at)"
            ),
            {
                "id": os.urandom(16).hex(),
                "uid": user_id,
                "title": "Test",
                "body": "Test body",
                "read_at": read_at,
                "created_at": created_at,
            },
        )
        conn.commit()


def _index_exists(engine, index_name="uq_notification_memory_proposals_unread"):
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'index' AND name = :name"
            ),
            {"name": index_name},
        )
        return result.fetchone() is not None


def _setup_schema_at_baseline(engine, alembic_cfg):
    """Create all tables at the b8762ecca1b7 baseline and stamp the version."""
    Base.metadata.create_all(engine)
    command.stamp(alembic_cfg, "b8762ecca1b7")


def test_upgrade_deduplicates_unread_notifications(alembic_cfg):
    """Upgrade deduplicates existing unread memory_proposals notifications."""
    engine = _engine(alembic_cfg)
    _setup_schema_at_baseline(engine, alembic_cfg)

    # Insert 3 duplicate unread memory_proposals notifications for user1
    _insert_notification(engine, "user1", "2026-12-12T10:00:00")
    _insert_notification(engine, "user1", "2026-12-12T11:00:00")
    _insert_notification(engine, "user1", "2026-12-12T12:00:00")

    # Insert one for user2 (should not be affected by user1's dedup)
    _insert_notification(engine, "user2", "2026-12-12T10:00:00")

    # Insert a read memory_proposals notification for user1 (should not be deduped)
    _insert_notification(engine, "user1", "2026-12-12T09:00:00", read_at="2026-12-12T13:00:00")

    # Upgrade to the dedup migration
    command.upgrade(alembic_cfg, "memproposal_notify_dedup")

    # Verify: exactly 1 unread notification per user
    assert _count_unread(engine, "user1") == 1
    assert _count_unread(engine, "user2") == 1

    # Verify: all rows preserved (4 for user1: 1 unread + 3 read, 1 for user2)
    assert _count_all(engine, "user1") == 4
    assert _count_all(engine, "user2") == 1

    # Verify: exactly 2 duplicates were marked as read (3 unread → 1 unread + 2 read)
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT COUNT(*) FROM assistant_notifications "
                "WHERE user_id = :uid AND type = 'memory_proposals' AND read_at IS NOT NULL"
            ),
            {"uid": "user1"},
        )
        assert result.scalar() == 3  # 2 duplicates + 1 already-read = 3 read

    # Verify: the remaining unread notification is the newest one
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT created_at FROM assistant_notifications "
                "WHERE user_id = :uid AND type = 'memory_proposals' AND read_at IS NULL"
            ),
            {"uid": "user1"},
        )
        row = result.fetchone()
        assert row is not None
        assert row[0] == "2026-12-12T12:00:00"


def test_upgrade_index_enforced(alembic_cfg):
    """The partial unique index prevents duplicate unread notifications."""
    engine = _engine(alembic_cfg)
    _setup_schema_at_baseline(engine, alembic_cfg)
    command.upgrade(alembic_cfg, "memproposal_notify_dedup")

    engine = _engine(alembic_cfg)

    # Insert one unread notification for user1
    _insert_notification(engine, "user1", "2026-12-12T10:00:00")

    # Verify index exists
    assert _index_exists(engine)

    # Trying to insert a second unread memory_proposals notification for user1
    # should fail due to the unique index
    with engine.connect() as conn:
        try:
            conn.execute(
                text(
                    "INSERT INTO assistant_notifications "
                    "(id, user_id, type, title, body, read_at, created_at) "
                    "VALUES (:id, :uid, 'memory_proposals', :title, :body, NULL, :created_at)"
                ),
                {
                    "id": os.urandom(16).hex(),
                    "uid": "user1",
                    "title": "Duplicate",
                    "body": "Duplicate body",
                    "read_at": None,
                    "created_at": "2026-12-12T11:00:00",
                },
            )
            conn.commit()
            pytest.fail("Expected IntegrityError for duplicate unread notification")
        except IntegrityError:
            conn.rollback()

    # Verify: still only 1 unread notification
    assert _count_unread(engine, "user1") == 1


def test_downgrade_removes_index_preserves_rows(alembic_cfg):
    """Downgrade removes the index without deleting notification rows."""
    engine = _engine(alembic_cfg)
    _setup_schema_at_baseline(engine, alembic_cfg)

    # Insert notifications
    _insert_notification(engine, "user1", "2026-12-12T10:00:00")
    _insert_notification(engine, "user1", "2026-12-12T11:00:00")
    _insert_notification(engine, "user2", "2026-12-12T10:00:00")

    # Upgrade to the dedup migration
    command.upgrade(alembic_cfg, "memproposal_notify_dedup")

    # Verify index exists before downgrade
    assert _index_exists(engine)

    # Downgrade to b8762ecca1b7
    command.downgrade(alembic_cfg, "b8762ecca1b7")

    # Verify: index is removed
    assert not _index_exists(engine)

    # Verify: all rows still exist (2 for user1: 1 unread + 1 read, 1 for user2)
    assert _count_all(engine, "user1") == 2
    assert _count_all(engine, "user2") == 1


def test_upgrade_with_no_duplicates_is_noop(alembic_cfg):
    """Upgrade succeeds when no duplicate unread notifications exist."""
    engine = _engine(alembic_cfg)
    _setup_schema_at_baseline(engine, alembic_cfg)

    # Insert one unread notification (no duplicates)
    _insert_notification(engine, "user1", "2026-12-12T10:00:00")

    # Upgrade should succeed without error
    command.upgrade(alembic_cfg, "memproposal_notify_dedup")

    # Verify: still exactly 1 unread notification
    assert _count_unread(engine, "user1") == 1
    assert _count_all(engine, "user1") == 1


def _insert_notification(engine, user_id, created_at, read_at=None):
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO assistant_notifications "
                "(id, user_id, type, title, body, read_at, created_at) "
                "VALUES (:id, :uid, 'memory_proposals', :title, :body, :read_at, :created_at)"
            ),
            {
                "id": os.urandom(16).hex(),
                "uid": user_id,
                "title": "Test",
                "body": "Test body",
                "read_at": read_at,
                "created_at": created_at,
            },
        )
        conn.commit()
