"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.models import Class, Holiday, Room, Weekday


def text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


def whole_minutes(value: time) -> time:
    if value.tzinfo is not None or value.second or value.microsecond:
        raise ValueError("use HH:MM, without seconds or time zone")
    return value


RoomName = text(100)
Building = text(100)
Capacity = Annotated[int, Field(gt=0, le=100_000)]
# "10:00" in and out (campus local time, no seconds).
ClockTime = Annotated[
    time, AfterValidator(whole_minutes), PlainSerializer(lambda t: t.strftime("%H:%M"), str)
]


class _Patch(BaseModel):
    """PATCH body: send only what changes; a sent field must not be null."""

    @field_validator("*", mode="before")
    @classmethod
    def sent_fields_are_not_null(cls, value, info: ValidationInfo):
        # Runs only for fields that are sent, so the error names the field.
        if value is None:
            raise ValueError(f"{info.field_name} cannot be null")
        return value


class RoomIn(BaseModel):
    name: RoomName
    building: Building
    capacity: Capacity


class RoomPatch(_Patch):
    name: RoomName | None = None
    building: Building | None = None
    capacity: Capacity | None = None


class RoomOut(BaseModel):
    id: uuid.UUID
    name: str
    building: str
    capacity: int
    created_at: datetime
    updated_at: datetime


class ClassIn(BaseModel):
    """Teacher and semester come from the course (decision 032): sending them, or the old
    `name`, is a 422, so an old client learns about the change instead of being ignored."""

    model_config = ConfigDict(extra="forbid")

    course_id: uuid.UUID
    room_id: uuid.UUID
    weekday: Weekday
    start_time: ClockTime
    end_time: ClockTime

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, value: time, info: ValidationInfo) -> time:
        start = info.data.get("start_time")  # missing when start_time was invalid itself
        if start is not None and value <= start:
            raise ValueError("end_time must be after start_time")
        return value


class ClassPatch(_Patch):
    """Room and time only; the course of a class never changes (delete and create instead)."""

    model_config = ConfigDict(extra="forbid")

    room_id: uuid.UUID | None = None
    weekday: Weekday | None = None
    start_time: ClockTime | None = None
    end_time: ClockTime | None = None


class ClassOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    semester_id: uuid.UUID
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: Weekday
    start_time: ClockTime
    end_time: ClockTime
    created_at: datetime
    updated_at: datetime


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def room_out(room: Room) -> RoomOut:
    return RoomOut.model_validate(room, from_attributes=True)


def class_out(row: Class) -> ClassOut:
    return ClassOut.model_validate(row, from_attributes=True)


# --- holidays (decision 052) ---

HolidayName = text(100)
Days = Annotated[int, Field(ge=1, le=60)]


class HolidayIn(BaseModel):
    name: HolidayName
    start_date: date
    days: Days


class HolidayPatch(_Patch):
    name: HolidayName | None = None
    start_date: date | None = None
    days: Days | None = None


class HolidayOut(BaseModel):
    id: uuid.UUID
    name: str
    start_date: date
    end_date: date
    days: int
    created_at: datetime
    updated_at: datetime


def last_day(start: date, days: int) -> date:
    return start + timedelta(days=days - 1)


def holiday_out(row: Holiday) -> HolidayOut:
    return HolidayOut(
        id=row.id,
        name=row.name,
        start_date=row.start_date,
        end_date=row.end_date,
        days=(row.end_date - row.start_date).days + 1,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
