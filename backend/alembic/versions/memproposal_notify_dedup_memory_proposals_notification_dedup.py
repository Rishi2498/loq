"""notification_memory_proposals_dedup

Revision ID: memproposal_notify_dedup
Revises: b8762ecca1b7
Create Date: 2026-12-13 00:00:00.000000

Adds a partial unique index on assistant_notifications(user_id, type)
WHERE read_at IS NULL AND type = 'memory_proposals', providing database-level
coordination that prevents duplicate unread memory-proposals notifications
from being created concurrently for the same user.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "memproposal_notify_dedup"
down_revision: Union[str, None] = "b8762ecca1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Dedupe existing unread memory_proposals notifications per user.
    # Keep the newest unread notification (ordered by created_at, then id),
    # mark older duplicates as read. Preserves every row.
    op.execute(
        """
        UPDATE assistant_notifications
        SET read_at = CURRENT_TIMESTAMP
        WHERE type = 'memory_proposals'
          AND read_at IS NULL
          AND EXISTS (
            SELECT 1 FROM assistant_notifications n2
            WHERE n2.type = 'memory_proposals'
              AND n2.read_at IS NULL
              AND n2.user_id = assistant_notifications.user_id
              AND (
                n2.created_at > assistant_notifications.created_at
                OR (n2.created_at = assistant_notifications.created_at
                    AND n2.id > assistant_notifications.id)
              )
          )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_notification_memory_proposals_unread "
        "ON assistant_notifications (user_id, type) "
        "WHERE read_at IS NULL AND type = 'memory_proposals'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_notification_memory_proposals_unread")
