"""ai_provider_config

Revision ID: ai_provider_config
Revises: research_tables
Create Date: 2026-12-26 00:00:00.000000

Adds the ai_provider_config table (per-provider encrypted API key, selected
model and default flag) used by Settings -> AI Providers.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "ai_provider_config"
down_revision: Union[str, None] = "research_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_provider_config",
        sa.Column("provider", sa.String(), primary_key=True),
        sa.Column("encrypted_key", sa.Text(), nullable=True),
        sa.Column("key_hint", sa.String(), nullable=True),
        sa.Column("selected_model", sa.String(), nullable=True),
        sa.Column("is_default", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ai_provider_config")
