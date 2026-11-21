"""index on sessions.opened_at for GET /records, one session per class and start (decision 042)

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_sessions_opened_at", "sessions", ["opened_at"])
    op.create_unique_constraint("uq_sessions_class_opened", "sessions", ["class_id", "opened_at"])


def downgrade() -> None:
    op.drop_constraint("uq_sessions_class_opened", "sessions", type_="unique")
    op.drop_index("ix_sessions_opened_at", table_name="sessions")
