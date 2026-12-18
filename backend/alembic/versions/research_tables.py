"""research_tables

Revision ID: research_tables
Revises: memproposal_notify_dedup
Create Date: 2026-12-13 00:00:00.000000

Adds research_briefs, research_schedules, and research_schedule_runs tables.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision: str = "research_tables"
down_revision: Union[str, None] = "memproposal_notify_dedup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_briefs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("topic", sa.String(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("sources", sa.Text(), nullable=False, default="[]"),
        sa.Column("source_count", sa.Integer(), nullable=False, default=0),
        sa.Column("status", sa.String(), nullable=False, default="completed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_research_briefs_user_id"), "research_briefs", ["user_id"])

    op.create_table(
        "research_schedules",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("topic", sa.String(), nullable=False),
        sa.Column("sources", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interval_minutes", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, default="scheduled"),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_brief_id", sa.String(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_research_schedules_user_id"), "research_schedules", ["user_id"])

    op.create_table(
        "research_schedule_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("schedule_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("brief_id", sa.String(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_research_schedule_runs_schedule_id"), "research_schedule_runs", ["schedule_id"])
    op.create_index(op.f("ix_research_schedule_runs_user_id"), "research_schedule_runs", ["user_id"])


def downgrade() -> None:
    op.drop_table("research_schedule_runs")
    op.drop_table("research_schedules")
    op.drop_table("research_briefs")
