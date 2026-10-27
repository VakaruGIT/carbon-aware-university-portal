"""rooms and classes

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

WEEKDAYS = "'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'"


def timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "rooms",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("building", sa.String(100), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("capacity > 0", name="ck_rooms_capacity"),
    )
    op.create_index("uq_rooms_name", "rooms", [sa.text("lower(name)")], unique=True)
    op.create_table(
        "classes",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column(
            "room_id", sa.Uuid(), sa.ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("weekday", sa.String(9), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("end_time > start_time", name="ck_classes_times"),
        sa.CheckConstraint(f"weekday in ({WEEKDAYS})", name="ck_classes_weekday"),
    )


def downgrade() -> None:
    op.drop_table("classes")
    op.drop_index("uq_rooms_name", table_name="rooms")
    op.drop_table("rooms")
