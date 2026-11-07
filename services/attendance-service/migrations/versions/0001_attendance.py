"""sessions, roster and check-ins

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
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("class_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("closes_at > opened_at", name="ck_sessions_times"),
    )
    op.create_index("ix_sessions_class_id", "sessions", ["class_id"])
    op.create_index("ix_sessions_teacher_id", "sessions", ["teacher_id"])
    op.create_table(
        "roster",
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("student_id", sa.Uuid(), primary_key=True),
    )
    op.create_table(
        "check_ins",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("session_id", "student_id", name="uq_check_ins_session_student"),
        sa.ForeignKeyConstraint(
            ["session_id", "student_id"],
            ["roster.session_id", "roster.student_id"],
            name="fk_check_ins_roster",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_check_ins_student_id", "check_ins", ["student_id"])


def downgrade() -> None:
    op.drop_table("check_ins")
    op.drop_table("roster")
    op.drop_table("sessions")
