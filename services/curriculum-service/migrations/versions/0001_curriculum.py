"""programmes, subjects, semesters, courses, programme and course enrolments (decision 031)

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def uuid_pk() -> sa.Column:
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def fk(column: str, table: str, index: bool = True) -> sa.Column:
    return sa.Column(
        column, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="RESTRICT"), nullable=False,
        index=index,
    )  # fmt: skip


def upgrade() -> None:
    op.create_table(
        "programmes",
        uuid_pk(),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("degree", sa.String(8), nullable=False),
        sa.Column("semesters", sa.Integer(), nullable=False),
        sa.Column("ects_total", sa.Integer(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("degree in ('bachelor', 'master')", name="ck_programmes_degree"),
        sa.CheckConstraint("semesters between 1 and 12", name="ck_programmes_semesters"),
        sa.CheckConstraint("ects_total > 0", name="ck_programmes_ects_total"),
    )
    op.execute("CREATE UNIQUE INDEX uq_programmes_code ON programmes (lower(code))")

    op.create_table(
        "subjects",
        uuid_pk(),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("ects", sa.Integer(), nullable=False),
        fk("programme_id", "programmes"),
        sa.Column("semester_number", sa.Integer(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("ects between 1 and 30", name="ck_subjects_ects"),
        sa.CheckConstraint("semester_number >= 1", name="ck_subjects_semester_number"),
    )
    op.execute("CREATE UNIQUE INDEX uq_subjects_code ON subjects (lower(code))")

    op.create_table(
        "semesters",
        uuid_pk(),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("end_date > start_date", name="ck_semesters_dates"),
    )
    op.execute("CREATE UNIQUE INDEX uq_semesters_name ON semesters (lower(name))")

    op.create_table(
        "courses",
        uuid_pk(),
        fk("subject_id", "subjects", index=False),  # the unique pair below indexes it
        fk("semester_id", "semesters"),
        sa.Column("teacher_id", sa.Uuid(), nullable=False, index=True),
        *timestamps(),
        sa.UniqueConstraint("subject_id", "semester_id", name="uq_courses_subject_semester"),
    )

    op.create_table(
        "programme_enrolments",
        sa.Column("student_id", sa.Uuid(), primary_key=True),
        fk("programme_id", "programmes"),
        sa.Column("semester_number", sa.Integer(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("semester_number >= 1", name="ck_programme_enrolments_semester_number"),
    )

    op.create_table(
        "course_enrolments",
        uuid_pk(),
        sa.Column("student_id", sa.Uuid(), nullable=False, index=True),
        fk("course_id", "courses"),
        *timestamps(),
        sa.UniqueConstraint("student_id", "course_id", name="uq_course_enrolments_student_course"),
    )


def downgrade() -> None:
    for table in (
        "course_enrolments",
        "programme_enrolments",
        "courses",
        "semesters",
        "subjects",
        "programmes",
    ):
        op.drop_table(table)
