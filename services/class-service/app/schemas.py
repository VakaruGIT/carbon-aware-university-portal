"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import datetime, time
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    PlainSerializer,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.models import Class, Room, Weekday


def text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


def whole_minutes(value: time) -> time:
    if value.tzinfo is not None or value.second or value.microsecond:
        raise ValueError("use HH:MM, without seconds or time zone")
    return value


Name = text(200)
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
    name: Name
    teacher_id: uuid.UUID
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
    name: Name | None = None
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    weekday: Weekday | None = None
    start_time: ClockTime | None = None
    end_time: ClockTime | None = None


class ClassOut(BaseModel):
    id: uuid.UUID
    name: str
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
