"""students and teachers

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, extra in (
        ("students", sa.Column("group_name", sa.String(50), nullable=False)),
        ("teachers", sa.Column("department", sa.String(100), nullable=False)),
    ):
        op.create_table(
            table,
            sa.Column(
                "id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")
            ),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("email", sa.String(320), nullable=False),
            extra,
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint("email", name=f"uq_{table}_email"),
        )


def downgrade() -> None:
    op.drop_table("teachers")
    op.drop_table("students")
