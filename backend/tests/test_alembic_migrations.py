"""Alembic migration chain verification (runs the real migrations).

Most tests build the schema with ``Base.metadata.create_all``, which would
hide a migration that no longer matches the models. These tests run the
actual migration chain on a throwaway SQLite file.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from assistant import models  # noqa: F401  (registers tables on Base)
from assistant.db import Base

BACKEND = Path(__file__).resolve().parent.parent
M13_REVISION = "b8762ecca1b7"
M13_PARENT = "fe3c1e7b075d"
M13_TABLES = ("memory_extraction_jobs", "memory_proposal_items")


def _config(db_path: Path) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    # Absolute so the test does not depend on the working directory.
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


@pytest.fixture
def cfg(tmp_path):
    return _config(tmp_path / "migrated.sqlite")


def _inspector(cfg):
    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    try:
        return engine, inspect(engine)
    except Exception:
        engine.dispose()
        raise


def test_migration_chain_has_a_single_head(cfg):
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == [M13_REVISION]


def test_m13_revision_sits_on_the_existing_chain(cfg):
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision(M13_REVISION).down_revision == M13_PARENT


def test_upgrade_head_creates_the_m13_tables(cfg):
    command.upgrade(cfg, "head")
    engine, insp = _inspector(cfg)
    try:
        tables = set(insp.get_table_names())
        for name in M13_TABLES:
            assert name in tables
    finally:
        engine.dispose()


@pytest.mark.parametrize("table", M13_TABLES)
def test_migrated_columns_match_the_models(cfg, table):
    command.upgrade(cfg, "head")
    engine, insp = _inspector(cfg)
    try:
        migrated = {c["name"]: c for c in insp.get_columns(table)}
        modelled = {c.name: c for c in Base.metadata.tables[table].columns}

        assert set(migrated) == set(modelled)
        for name, column in modelled.items():
            assert migrated[name]["nullable"] == column.nullable, (
                f"{table}.{name} nullability differs between migration and model"
            )
    finally:
        engine.dispose()


def test_migrated_idempotency_constraints_exist(cfg):
    """The unique constraints the code relies on for idempotency must exist
    in a MIGRATED database, not just in create_all test databases."""
    command.upgrade(cfg, "head")
    engine, insp = _inspector(cfg)
    try:
        jobs = {c["name"]: c["column_names"]
                for c in insp.get_unique_constraints("memory_extraction_jobs")}
        assert jobs["uq_memory_extraction_job_request"] == ["user_id", "request_key"]

        items = {c["name"]: c["column_names"]
                 for c in insp.get_unique_constraints("memory_proposal_items")}
        assert items["uq_memory_proposal_job_content"] == ["job_id", "content_hash"]

        fks = insp.get_foreign_keys("memory_proposal_items")
        assert any(
            fk["referred_table"] == "memory_extraction_jobs"
            and fk["constrained_columns"] == ["job_id"]
            for fk in fks
        )
    finally:
        engine.dispose()


def test_m13_downgrade_then_upgrade_round_trips(cfg):
    command.upgrade(cfg, "head")
    command.downgrade(cfg, M13_PARENT)

    engine, insp = _inspector(cfg)
    try:
        tables = set(insp.get_table_names())
        for name in M13_TABLES:
            assert name not in tables
        # Earlier assistant data is untouched by the M13 downgrade.
        assert "personal_memories" in tables or any(
            t.startswith("assistant_") or t.startswith("personal_") for t in tables
        )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    engine, insp = _inspector(cfg)
    try:
        for name in M13_TABLES:
            assert name in set(insp.get_table_names())
    finally:
        engine.dispose()


def test_full_downgrade_to_base_and_back(cfg):
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_migration_preserves_existing_rows(cfg):
    """Upgrading from the parent revision must not drop earlier user data."""
    command.upgrade(cfg, M13_PARENT)

    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO personal_memories "
                "(id, user_id, category, content, importance_score, "
                "confidence_score, is_active, is_deleted) "
                "VALUES ('keep-me', 'user1', 'profile', 'kept', 5, 5, 1, 0)"
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    try:
        with engine.connect() as conn:
            rows = conn.exec_driver_sql(
                "SELECT content FROM personal_memories WHERE id = 'keep-me'"
            ).fetchall()
        assert rows == [("kept",)]
    finally:
        engine.dispose()
