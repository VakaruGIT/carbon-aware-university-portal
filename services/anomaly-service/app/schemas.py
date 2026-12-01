"""Response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.clients import Region
from app.reasons import ReasonSource
from app.window import Trigger


class WarningOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    student_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    score: float  # below 0; lower = stranger
    features: dict
    reason: str
    reason_source: ReasonSource
    created_at: datetime


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    started_at: datetime
    finished_at: datetime
    trigger: Trigger
    region: Region | None
    carbon: float | None
    rows_scored: int
    flagged: int
    energy_kwh: float | None
    emissions_g: float | None


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
