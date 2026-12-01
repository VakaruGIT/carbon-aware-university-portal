"""Tables of the database `anomaly`. Docs: services/anomaly-service/README.md -> Data."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.clients import Region
from app.reasons import ReasonSource
from app.window import Trigger


class Base(DeclarativeBase):
    pass


class Run(Base):
    """One scan: when, where it ran, why it ran, how much it found and what it cost."""

    __tablename__ = "runs"
    __table_args__ = (Index("ix_runs_started_at", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    trigger: Mapped[Trigger] = mapped_column(String(20))
    # Region the scan ran in (decision 047; the best region when the scheduler did not answer)
    region: Mapped[Region | None] = mapped_column(String(20))
    carbon: Mapped[float | None] = mapped_column(Float)  # its gCO2/kWh
    rows_scored: Mapped[int] = mapped_column(Integer)
    flagged: Mapped[int] = mapped_column(Integer)
    energy_kwh: Mapped[float | None] = mapped_column(Float)  # CodeCarbon (decision 047)
    emissions_g: Mapped[float | None] = mapped_column(Float)  # energy_kwh x carbon


class Flag(Base):
    """A warning: one student in one course looked unusual the bad way (decision 042).
    Student, course and teacher are copies from attendance-service: no foreign keys across
    databases (rule 2)."""

    __tablename__ = "warnings"
    __table_args__ = (
        Index("ix_warnings_run_id", "run_id"),
        Index("ix_warnings_teacher_id", "teacher_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    teacher_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    score: Mapped[float] = mapped_column(Float)
    features: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(400))
    reason_source: Mapped[ReasonSource] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
