"""classes belong to a course (decision 032)

Every existing class is deleted: it has no course and is seed data only. `name` goes (the subject
name is in curriculum-service); `course_id` and `semester_id` come in. The downgrade restores the
columns, not the deleted rows.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM classes")
    op.drop_column("classes", "name")
    op.add_column("classes", sa.Column("course_id", sa.Uuid(), nullable=False))
    op.add_column("classes", sa.Column("semester_id", sa.Uuid(), nullable=False))
    op.create_index("ix_classes_course_id", "classes", ["course_id"])
    # The overlap check looks for classes of one semester on one weekday.
    op.create_index("ix_classes_semester_weekday", "classes", ["semester_id", "weekday"])


def downgrade() -> None:
    op.execute("DELETE FROM classes")  # rows without a name cannot go back
    op.drop_index("ix_classes_semester_weekday", table_name="classes")
    op.drop_index("ix_classes_course_id", table_name="classes")
    op.drop_column("classes", "semester_id")
    op.drop_column("classes", "course_id")
    op.add_column("classes", sa.Column("name", sa.String(200), nullable=False))
