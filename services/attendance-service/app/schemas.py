"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.codes import MAX_CODE_LENGTH


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    class_id: uuid.UUID


class SessionOut(BaseModel):
    id: uuid.UUID
    class_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    opened_at: datetime
    closes_at: datetime
    closed_at: datetime | None
    roster_size: int
    check_in_count: int


class CodeOut(BaseModel):
    code: str
    expires_in: int  # seconds until the code changes


class CheckInIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Checked in app/codes.py; the length cap keeps junk out before any work.
    code: Annotated[str, StringConstraints(min_length=1, max_length=MAX_CODE_LENGTH)]


class CheckInOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    checked_at: datetime


class RosterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: uuid.UUID


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
