"""Tables of the database `schedule`. Docs: services/schedule-service/README.md -> Data."""

import uuid
from datetime import date, datetime, time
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
    Time,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Weekday(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


WEEKDAYS_SQL = ", ".join(f"'{day.value}'" for day in Weekday)


class Base(DeclarativeBase):
    pass


class Room(Base):
    __tablename__ = "rooms"
    # Case-insensitive, enforced by the database for every writer.
    __table_args__ = (
        Index("uq_rooms_name", text("lower(name)"), unique=True),
        CheckConstraint("capacity > 0", name="ck_rooms_capacity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(100))
    building: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Class(Base):
    """One weekly session of a course (decision 032). `teacher_id` and `semester_id` are copies
    of the course's, made on create; curriculum-service refuses a teacher change while classes
    exist."""

    __tablename__ = "classes"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_classes_times"),
        CheckConstraint(f"weekday in ({WEEKDAYS_SQL})", name="ck_classes_weekday"),
        Index("ix_classes_semester_weekday", "semester_id", "weekday"),  # the overlap check
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    # In curriculum-service and people-service: no foreign keys across databases (rule 2).
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    semester_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    teacher_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id", ondelete="RESTRICT"))
    weekday: Mapped[Weekday] = mapped_column(
        # Stored as text; the CHECK above is the database-side guard (migration 0001).
        Enum(
            Weekday,
            native_enum=False,
            length=9,
            create_constraint=False,
            values_callable=lambda days: [day.value for day in days],
        )
    )
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Holiday(Base):
    """Days without classes, e.g. a winter break (decision 052). The API takes a first day and a
    number of days; the last day is stored, so "which holidays cover this day" is a plain range
    query."""

    __tablename__ = "holidays"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_holidays_dates"),
        Index("ix_holidays_dates", "start_date", "end_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
