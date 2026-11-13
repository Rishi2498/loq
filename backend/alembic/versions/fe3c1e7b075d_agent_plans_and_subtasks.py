"""agent_plans_and_subtasks

Revision ID: fe3c1e7b075d
Revises: 3c3530494907
Create Date: 2026-11-13 11:48:36.261246

Adds ``agent_plans`` and ``agent_subtasks`` tables for the Phase 5
intelligent agent core. Plans are owner-scoped and persist execution
state so they can be audited, cancelled, or resumed.

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fe3c1e7b075d'
down_revision: Union[str, None] = '3c3530494907'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: create agent_plans and agent_subtasks tables."""
    op.create_table(
        'agent_plans',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('goal', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_agent_plans_user_id'),
                    'agent_plans', ['user_id'], unique=False)
    op.create_index(op.f('ix_agent_plans_status'),
                    'agent_plans', ['status'], unique=False)

    op.create_table(
        'agent_subtasks',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('plan_id', sa.String(), nullable=False),
        sa.Column('step_order', sa.Integer(), nullable=False),
        sa.Column('description', sa.String(), nullable=False),
        sa.Column('tool', sa.String(), nullable=True),
        sa.Column('depends_on', sa.Text(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('input', sa.Text(), nullable=True),
        sa.Column('output', sa.Text(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['plan_id'], ['agent_plans.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_agent_subtasks_plan_id'),
                    'agent_subtasks', ['plan_id'], unique=False)
    op.create_index(op.f('ix_agent_subtasks_status'),
                    'agent_subtasks', ['status'], unique=False)


def downgrade() -> None:
    """Downgrade schema: drop agent_subtasks and agent_plans tables."""
    op.drop_index(op.f('ix_agent_subtasks_status'),
                  table_name='agent_subtasks')
    op.drop_index(op.f('ix_agent_subtasks_plan_id'),
                  table_name='agent_subtasks')
    op.drop_table('agent_subtasks')
    op.drop_index(op.f('ix_agent_plans_status'),
                  table_name='agent_plans')
    op.drop_index(op.f('ix_agent_plans_user_id'),
                  table_name='agent_plans')
    op.drop_table('agent_plans')
