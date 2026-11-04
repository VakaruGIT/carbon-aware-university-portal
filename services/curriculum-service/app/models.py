"""Tables of the database `curriculum` (decision 031). Docs: README.md -> Data.

Words: a **subject** is a programme's curriculum entry with ECTS in one semester number; a
**semester** is a calendar period; a **course** is a subject taught in a semester by one teacher.

Rules that fit one row (unique codes, ECTS range, end after start …) are also enforced by the
database, so a script or a psql session cannot break them. Rules that need another table
(a subject's semester number within its programme, the course enrolment rule) are checked by the
API. `teacher_id` and `student_id` are people-service ids: no foreign key across databases
(rule 2)."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Degree(StrEnum):
    BACHELOR = "bachelor"
    MASTER = "master"


DEGREES_SQL = ", ".join(f"'{degree.value}'" for degree in Degree)


class Base(DeclarativeBase):
    pass


class Timestamps:
    """created_at / updated_at from the database clock, as in the other services."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))


class Programme(Timestamps, Base):
    __tablename__ = "programmes"
    __table_args__ = (
        Index("uq_programmes_code", text("lower(code)"), unique=True),
        CheckConstraint(f"degree in ({DEGREES_SQL})", name="ck_programmes_degree"),
        CheckConstraint("semesters between 1 and 12", name="ck_programmes_semesters"),
        CheckConstraint("ects_total > 0", name="ck_programmes_ects_total"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(10))  # BCS, MCC …
    name: Mapped[str] = mapped_column(String(200))
    degree: Mapped[Degree] = mapped_column(
        # Stored as text; the CHECK above is the database-side guard.
        Enum(
            Degree,
            native_enum=False,
            length=8,
            create_constraint=False,
            values_callable=lambda degrees: [degree.value for degree in degrees],
        )
    )
    semesters: Mapped[int] = mapped_column(Integer)  # how many semester numbers it has
    ects_total: Mapped[int] = mapped_column(Integer)


class Subject(Timestamps, Base):
    """One programme's own copy of a subject (decision 031): same name, other programme,
    other row."""

    __tablename__ = "subjects"
    __table_args__ = (
        Index("uq_subjects_code", text("lower(code)"), unique=True),
        CheckConstraint("ects between 1 and 30", name="ck_subjects_ects"),
        CheckConstraint("semester_number >= 1", name="ck_subjects_semester_number"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(20))  # BCS-1-03
    name: Mapped[str] = mapped_column(String(200))
    ects: Mapped[int] = mapped_column(Integer)
    programme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programmes.id", ondelete="RESTRICT"), index=True
    )
    semester_number: Mapped[int] = mapped_column(Integer)  # <= programme.semesters: API check


class Semester(Timestamps, Base):
    """A calendar period, e.g. Winter 2026/27."""

    __tablename__ = "semesters"
    __table_args__ = (
        Index("uq_semesters_name", text("lower(name)"), unique=True),
        CheckConstraint("end_date > start_date", name="ck_semesters_dates"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(50))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class Course(Timestamps, Base):
    """A subject taught in one semester, with exactly one teacher."""

    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("subject_id", "semester_id", name="uq_courses_subject_semester"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    semester_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT"), index=True
    )
    teacher_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)  # people-service: no FK


class ProgrammeEnrolment(Timestamps, Base):
    """The programme and current semester number of a student: one per student."""

    __tablename__ = "programme_enrolments"
    __table_args__ = (
        CheckConstraint("semester_number >= 1", name="ck_programme_enrolments_semester_number"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)  # people-service id
    programme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programmes.id", ondelete="RESTRICT"), index=True
    )
    semester_number: Mapped[int] = mapped_column(Integer)  # <= programme.semesters: API check


class CourseEnrolment(Timestamps, Base):
    """A student attending a course."""

    __tablename__ = "course_enrolments"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", name="uq_course_enrolments_student_course"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)  # people-service: no FK
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
