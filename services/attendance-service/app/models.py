"""Tables of the database `attendance`. Docs: services/attendance-service/README.md -> Data."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ClassSession(Base):
    """One sitting of a class (decision 038). `course_id` and `teacher_id` are copies of the
    class's, made at open; no foreign keys across databases (rule 2)."""

    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("closes_at > opened_at", name="ck_sessions_times"),
        Index("ix_sessions_class_id", "class_id"),
        Index("ix_sessions_teacher_id", "teacher_id"),
        Index("ix_sessions_opened_at", "opened_at"),  # GET /records reads by time (decision 042)
        # One session per class and start time: two history imports cannot store it twice.
        UniqueConstraint("class_id", "opened_at", name="uq_sessions_class_opened"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    class_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    teacher_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RosterEntry(Base):
    """A student enrolled in the course when the session opened (copied from curriculum)."""

    __tablename__ = "roster"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)


class CheckIn(Base):
    """A student marked present. The database refuses a second one for the same session and a
    student who is not on the roster, also for concurrent requests."""

    __tablename__ = "check_ins"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_check_ins_session_student"),
        ForeignKeyConstraint(
            ["session_id", "student_id"],
            ["roster.session_id", "roster.student_id"],
            name="fk_check_ins_roster",
            ondelete="CASCADE",
        ),
        Index("ix_check_ins_student_id", "student_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
