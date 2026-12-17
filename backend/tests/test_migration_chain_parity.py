"""Migrated schema must match the ORM models (not just create_all).

Most tests build the schema with ``Base.metadata.create_all``, which hides a
migration that drifted from the models. These run the real chain.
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


@pytest.fixture
def cfg(tmp_path):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path / 'migrated.sqlite'}")
    return cfg


def _inspect(cfg):
    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    return engine, inspect(engine)


def test_chain_has_a_single_head(cfg):
    assert len(ScriptDirectory.from_config(cfg).get_heads()) == 1


def test_m13_revision_sits_on_the_existing_chain(cfg):
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision(M13_REVISION).down_revision == M13_PARENT


@pytest.mark.parametrize("table", M13_TABLES)
def test_migrated_columns_match_the_models(cfg, table):
    command.upgrade(cfg, "head")
    engine, insp = _inspect(cfg)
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


def test_idempotency_constraints_exist_in_a_migrated_database(cfg):
    command.upgrade(cfg, "head")
    engine, insp = _inspect(cfg)
    try:
        jobs = {c["name"]: c["column_names"]
                for c in insp.get_unique_constraints("memory_extraction_jobs")}
        assert jobs["uq_memory_extraction_job_request"] == ["user_id", "request_key"]
        items = {c["name"]: c["column_names"]
                 for c in insp.get_unique_constraints("memory_proposal_items")}
        assert items["uq_memory_proposal_job_content"] == ["job_id", "content_hash"]
    finally:
        engine.dispose()


def test_full_downgrade_to_base_and_back(cfg):
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_upgrade_preserves_existing_user_data(cfg):
    command.upgrade(cfg, M13_PARENT)
    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO personal_memories (id, user_id, category, content, "
                "importance_score, confidence_score, is_active, is_deleted) "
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
        assert [tuple(r) for r in rows] == [("kept",)]
    finally:
        engine.dispose()
