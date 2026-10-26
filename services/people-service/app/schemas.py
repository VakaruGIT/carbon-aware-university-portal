"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints, model_validator

from app.models import Student, Teacher


def text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


Name = text(200)
Group = text(50)
Department = text(100)
# Stored in lower case: Ana@x.org and ana@x.org are the same mailbox.
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class _Patch(BaseModel):
    """PATCH body: send only what changes; a sent field must not be null."""

    @model_validator(mode="after")
    def sent_fields_are_not_null(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class StudentIn(BaseModel):
    name: Name
    email: Email
    group: Group


class StudentPatch(_Patch):
    name: Name | None = None
    email: Email | None = None
    group: Group | None = None


class StudentOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    group: str
    created_at: datetime
    updated_at: datetime


class TeacherIn(BaseModel):
    name: Name
    email: Email
    department: Department


class TeacherPatch(_Patch):
    name: Name | None = None
    email: Email | None = None
    department: Department | None = None


class TeacherOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    department: str
    created_at: datetime
    updated_at: datetime


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def student_out(student: Student) -> StudentOut:
    return StudentOut(
        id=student.id,
        name=student.name,
        email=student.email,
        group=student.group_name,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def teacher_out(teacher: Teacher) -> TeacherOut:
    return TeacherOut(
        id=teacher.id,
        name=teacher.name,
        email=teacher.email,
        department=teacher.department,
        created_at=teacher.created_at,
        updated_at=teacher.updated_at,
    )
