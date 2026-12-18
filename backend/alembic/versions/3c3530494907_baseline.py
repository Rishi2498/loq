"""baseline

Revision ID: 3c3530494907
Revises: 
Create Date: 2026-11-13 09:14:59.590868

Baseline migration matching the existing SQLAlchemy schema.
Creates all personal assistant tables. For existing Phase 4A databases
that already contain these tables, use ``alembic stamp 3c3530494907``
to mark the version without re-running DDL.

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision: str = '3c3530494907'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: create all personal assistant tables."""

    # --- conversation_sessions ---
    op.create_table(
        'conversation_sessions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_conversation_sessions_user_id'),
                    'conversation_sessions', ['user_id'], unique=False)

    # --- conversation_messages ---
    op.create_table(
        'conversation_messages',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['conversation_sessions.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_conversation_messages_session_id'),
                    'conversation_messages', ['session_id'], unique=False)

    # --- personal_tasks ---
    op.create_table(
        'personal_tasks',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_personal_tasks_user_id'),
                    'personal_tasks', ['user_id'], unique=False)

    # --- personal_notes ---
    op.create_table(
        'personal_notes',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_personal_notes_user_id'),
                    'personal_notes', ['user_id'], unique=False)

    # --- personal_memories ---
    op.create_table(
        'personal_memories',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('category', sa.String(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('source_reference', sa.String(), nullable=True),
        sa.Column('importance_score', sa.Integer(), nullable=True),
        sa.Column('confidence_score', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_accessed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Integer(), nullable=True),
        sa.Column('is_deleted', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_personal_memories_user_id'),
                    'personal_memories', ['user_id'], unique=False)

    # --- personal_reminders ---
    op.create_table(
        'personal_reminders',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('timezone', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_notified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('related_task_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_personal_reminders_user_id'),
                    'personal_reminders', ['user_id'], unique=False)
    op.create_index(op.f('ix_personal_reminders_due_at'),
                    'personal_reminders', ['due_at'], unique=False)
    op.create_index(op.f('ix_personal_reminders_status'),
                    'personal_reminders', ['status'], unique=False)
    op.create_index(op.f('ix_personal_reminders_related_task_id'),
                    'personal_reminders', ['related_task_id'], unique=False)

    # --- assistant_notifications ---
    op.create_table(
        'assistant_notifications',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('reminder_id', sa.String(), nullable=True),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_assistant_notifications_user_id'),
                    'assistant_notifications', ['user_id'], unique=False)
    op.create_index(op.f('ix_assistant_notifications_reminder_id'),
                    'assistant_notifications', ['reminder_id'], unique=False)
    with op.batch_alter_table('assistant_notifications') as batch_op:
        batch_op.create_unique_constraint(
            'uq_notification_reminder_cycle',
            ['reminder_id', 'due_at']
        )

    # --- tool_executions ---
    op.create_table(
        'tool_executions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=True),
        sa.Column('tool_name', sa.String(), nullable=False),
        sa.Column('step_order', sa.Integer(), nullable=True),
        sa.Column('depends_on', sa.Text(), nullable=True),
        sa.Column('inputs', sa.Text(), nullable=True),
        sa.Column('arguments_hash', sa.String(), nullable=True),
        sa.Column('approval_required', sa.Integer(), nullable=True),
        sa.Column('approval_status', sa.String(), nullable=True),
        sa.Column('approval_expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('execution_claimed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('result', sa.Text(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_tool_executions_user_id'),
                    'tool_executions', ['user_id'], unique=False)
    op.create_index(op.f('ix_tool_executions_session_id'),
                    'tool_executions', ['session_id'], unique=False)
    op.create_index(op.f('ix_tool_executions_tool_name'),
                    'tool_executions', ['tool_name'], unique=False)

    # --- personal_users (Phase 4B.1: authentication) ---
    op.create_table(
        'personal_users',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('username', sa.String(), nullable=False),
        sa.Column('password_hash', sa.String(), nullable=False),
        sa.Column('is_active', sa.Integer(), nullable=False),
        sa.Column('is_superuser', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_personal_users_email'),
                    'personal_users', ['email'], unique=True)
    op.create_index(op.f('ix_personal_users_username'),
                    'personal_users', ['username'], unique=True)


def downgrade() -> None:
    """Downgrade schema: drop all personal assistant tables."""

    op.drop_index(op.f('ix_personal_users_username'), table_name='personal_users')
    op.drop_index(op.f('ix_personal_users_email'), table_name='personal_users')
    op.drop_table('personal_users')

    op.drop_index(op.f('ix_tool_executions_tool_name'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_session_id'), table_name='tool_executions')
    op.drop_index(op.f('ix_tool_executions_user_id'), table_name='tool_executions')
    op.drop_table('tool_executions')

    with op.batch_alter_table('assistant_notifications') as batch_op:
        batch_op.drop_constraint('uq_notification_reminder_cycle')
    op.drop_index(op.f('ix_assistant_notifications_reminder_id'),
                  table_name='assistant_notifications')
    op.drop_index(op.f('ix_assistant_notifications_user_id'),
                  table_name='assistant_notifications')
    op.drop_table('assistant_notifications')

    op.drop_index(op.f('ix_personal_reminders_related_task_id'),
                  table_name='personal_reminders')
    op.drop_index(op.f('ix_personal_reminders_status'),
                  table_name='personal_reminders')
    op.drop_index(op.f('ix_personal_reminders_due_at'),
                  table_name='personal_reminders')
    op.drop_index(op.f('ix_personal_reminders_user_id'),
                  table_name='personal_reminders')
    op.drop_table('personal_reminders')

    op.drop_index(op.f('ix_personal_memories_user_id'),
                  table_name='personal_memories')
    op.drop_table('personal_memories')

    op.drop_index(op.f('ix_personal_notes_user_id'),
                  table_name='personal_notes')
    op.drop_table('personal_notes')

    op.drop_index(op.f('ix_personal_tasks_user_id'),
                  table_name='personal_tasks')
    op.drop_table('personal_tasks')

    op.drop_index(op.f('ix_conversation_messages_session_id'),
                  table_name='conversation_messages')
    op.drop_table('conversation_messages')

    op.drop_index(op.f('ix_conversation_sessions_user_id'),
                  table_name='conversation_sessions')
    op.drop_table('conversation_sessions')
