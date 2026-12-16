"""memory_extraction_jobs_and_proposals

Revision ID: b8762ecca1b7
Revises: fe3c1e7b075d
Create Date: 2026-12-12 16:30:00.000000

Adds durable memory extraction jobs and pending memory proposal items.
Proposals are review-only; no PersonalMemory rows are created automatically.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b8762ecca1b7"
down_revision: Union[str, None] = "fe3c1e7b075d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "memory_extraction_jobs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("source_message_id", sa.String(), nullable=True),
        sa.Column("request_key", sa.String(), nullable=False),
        sa.Column("conversation_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_run_at", sa.DateTime(), nullable=True),
        sa.Column("claimed_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "request_key", name="uq_memory_extraction_job_request"),
    )
    op.create_index(op.f("ix_memory_extraction_jobs_user_id"), "memory_extraction_jobs", ["user_id"], unique=False)
    op.create_index(op.f("ix_memory_extraction_jobs_session_id"), "memory_extraction_jobs", ["session_id"], unique=False)
    op.create_index(op.f("ix_memory_extraction_jobs_source_message_id"), "memory_extraction_jobs", ["source_message_id"], unique=False)
    op.create_index(op.f("ix_memory_extraction_jobs_status"), "memory_extraction_jobs", ["status"], unique=False)
    op.create_index(op.f("ix_memory_extraction_jobs_next_run_at"), "memory_extraction_jobs", ["next_run_at"], unique=False)
    op.create_index("ix_memory_extraction_jobs_status_next_run", "memory_extraction_jobs", ["status", "next_run_at"], unique=False)

    op.create_table(
        "memory_proposal_items",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("source_message_id", sa.String(), nullable=True),
        sa.Column("category", sa.String(), nullable=False, server_default="important_fact"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.String(), nullable=True),
        sa.Column("importance_score", sa.Integer(), nullable=True, server_default="5"),
        sa.Column("confidence_score", sa.Integer(), nullable=True, server_default="5"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("accepted_memory_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["memory_extraction_jobs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "content_hash", name="uq_memory_proposal_job_content"),
    )
    op.create_index(op.f("ix_memory_proposal_items_user_id"), "memory_proposal_items", ["user_id"], unique=False)
    op.create_index(op.f("ix_memory_proposal_items_job_id"), "memory_proposal_items", ["job_id"], unique=False)
    op.create_index(op.f("ix_memory_proposal_items_session_id"), "memory_proposal_items", ["session_id"], unique=False)
    op.create_index(op.f("ix_memory_proposal_items_source_message_id"), "memory_proposal_items", ["source_message_id"], unique=False)
    op.create_index(op.f("ix_memory_proposal_items_status"), "memory_proposal_items", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_memory_proposal_items_status"), table_name="memory_proposal_items")
    op.drop_index(op.f("ix_memory_proposal_items_source_message_id"), table_name="memory_proposal_items")
    op.drop_index(op.f("ix_memory_proposal_items_session_id"), table_name="memory_proposal_items")
    op.drop_index(op.f("ix_memory_proposal_items_job_id"), table_name="memory_proposal_items")
    op.drop_index(op.f("ix_memory_proposal_items_user_id"), table_name="memory_proposal_items")
    op.drop_table("memory_proposal_items")
    op.drop_index("ix_memory_extraction_jobs_status_next_run", table_name="memory_extraction_jobs")
    op.drop_index(op.f("ix_memory_extraction_jobs_next_run_at"), table_name="memory_extraction_jobs")
    op.drop_index(op.f("ix_memory_extraction_jobs_status"), table_name="memory_extraction_jobs")
    op.drop_index(op.f("ix_memory_extraction_jobs_source_message_id"), table_name="memory_extraction_jobs")
    op.drop_index(op.f("ix_memory_extraction_jobs_session_id"), table_name="memory_extraction_jobs")
    op.drop_index(op.f("ix_memory_extraction_jobs_user_id"), table_name="memory_extraction_jobs")
    op.drop_table("memory_extraction_jobs")
