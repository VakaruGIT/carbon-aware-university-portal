"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.codes import MAX_CODE_LENGTH

MAX_ROSTER = 500  # students per session; the largest seed course has 40
MAX_HISTORY_SESSIONS = 50  # past sessions per POST /history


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


class RecordOut(BaseModel):
    """One roster entry of one session: was the student there, and how late (decision 042)."""

    session_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    opened_at: datetime
    student_id: uuid.UUID
    present: bool
    minutes_late: float | None  # None when absent


class PastCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: uuid.UUID
    checked_at: AwareDatetime


class PastSession(BaseModel):
    """A session that happened before, with who was on the roster and who checked in."""

    model_config = ConfigDict(extra="forbid")

    class_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    opened_at: AwareDatetime
    roster: Annotated[list[uuid.UUID], Field(max_length=MAX_ROSTER)]
    check_ins: Annotated[list[PastCheckIn], Field(max_length=MAX_ROSTER)] = []


class HistoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sessions: Annotated[list[PastSession], Field(min_length=1, max_length=MAX_HISTORY_SESSIONS)]


class HistoryOut(BaseModel):
    added: int
    existing: int  # the same class and start time is already stored: skipped


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
