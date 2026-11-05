"""Request and response models (decision 017: snake_case, UUID ids, UTC timestamps).
Lengths and ranges match the table columns, so a bad value is a 422, never a database error."""

import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models import Degree


def text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


class Out(BaseModel):
    """Response model read straight from a table row."""

    model_config = ConfigDict(from_attributes=True)


class ProgrammeIn(BaseModel):
    code: text(10)  # BCS
    name: text(200)
    degree: Degree
    semesters: Annotated[int, Field(ge=1, le=12)]
    ects_total: Annotated[int, Field(ge=1, le=1000)]


class ProgrammeOut(Out):
    id: uuid.UUID
    code: str
    name: str
    degree: Degree
    semesters: int
    ects_total: int
    created_at: datetime
    updated_at: datetime


class SubjectIn(BaseModel):
    code: text(20)  # BCS-1-03
    name: text(200)
    ects: Annotated[int, Field(ge=1, le=30)]
    programme_id: uuid.UUID
    semester_number: Annotated[int, Field(ge=1, le=12)]  # <= programme.semesters: route check


class SubjectOut(Out):
    id: uuid.UUID
    code: str
    name: str
    ects: int
    programme_id: uuid.UUID
    semester_number: int
    created_at: datetime
    updated_at: datetime


class SemesterIn(BaseModel):
    name: text(50)  # Winter 2026/27
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def ends_after_start(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class SemesterOut(Out):
    id: uuid.UUID
    name: str
    start_date: date
    end_date: date
    created_at: datetime
    updated_at: datetime


class CourseIn(BaseModel):
    subject_id: uuid.UUID
    semester_id: uuid.UUID
    teacher_id: uuid.UUID  # people-service id


class CoursePatch(BaseModel):
    """Only the teacher can change; subject and semester make the course what it is."""

    teacher_id: uuid.UUID


class CourseOut(Out):
    id: uuid.UUID
    subject_id: uuid.UUID
    semester_id: uuid.UUID
    teacher_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class _Patch(BaseModel):
    """PATCH body: send only what changes; a sent field must not be null."""

    @model_validator(mode="after")
    def sent_fields_are_not_null(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


SemesterNumber = Annotated[int, Field(ge=1, le=12)]


class ProgrammeEnrolmentIn(BaseModel):
    student_id: uuid.UUID  # people-service id
    programme_id: uuid.UUID
    semester_number: SemesterNumber


class ProgrammeEnrolmentPatch(_Patch):
    """Next semester number, or a move to another programme."""

    programme_id: uuid.UUID | None = None
    semester_number: SemesterNumber | None = None


class ProgrammeEnrolmentOut(Out):
    student_id: uuid.UUID
    programme_id: uuid.UUID
    semester_number: int
    created_at: datetime
    updated_at: datetime


class CourseEnrolmentIn(BaseModel):
    student_id: uuid.UUID
    course_id: uuid.UUID


class CourseEnrolmentOut(Out):
    id: uuid.UUID
    student_id: uuid.UUID
    course_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class OverviewSubject(Out):
    id: uuid.UUID
    code: str
    name: str
    ects: int
    semester_number: int


class OverviewCourse(BaseModel):
    id: uuid.UUID
    teacher_id: uuid.UUID
    subject: OverviewSubject


class OverviewOut(BaseModel):
    """One student's study at a glance (decision 035): one call for the student pages."""

    student_id: uuid.UUID
    semester_number: int
    programme: ProgrammeOut
    semester: SemesterOut | None  # None while no semester exists
    courses: list[OverviewCourse]  # the student's courses in `semester`, by subject code


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
