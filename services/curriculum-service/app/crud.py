"""Small helpers shared by the routes."""

import uuid
from collections.abc import Sequence

from psycopg.errors import UniqueViolation
from sqlalchemy import ColumnElement, and_, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.errors import ApiError, ErrorType
from app.models import Base, Programme

# Unique constraint of the database -> the error the client sees (decision 031).
TAKEN = {
    "uq_programmes_code": (ErrorType.CODE_TAKEN, "A programme with code {} already exists."),
    "uq_subjects_code": (ErrorType.CODE_TAKEN, "A subject with code {} already exists."),
    "uq_semesters_name": (ErrorType.NAME_TAKEN, "A semester named {} already exists."),
    "uq_courses_subject_semester": (
        ErrorType.COURSE_EXISTS,
        "This subject already has a course in that semester.",
    ),
    "programme_enrolments_pkey": (
        ErrorType.ALREADY_IN_PROGRAMME,
        "Student {} already has a programme enrolment; change it with PATCH.",
    ),
    "uq_course_enrolments_student_course": (
        ErrorType.ALREADY_ENROLLED,
        "The student is already enrolled in this course.",
    ),
}


def get_or_404[T: Base](session: Session, model: type[T], item_id: uuid.UUID, what: str) -> T:
    item = session.get(model, item_id)
    if item is None:
        raise ApiError(ErrorType.NOT_FOUND, 404, f"No {what} with id {item_id}.")
    return item


def programme_or_422(session: Session, programme_id: uuid.UUID) -> Programme:
    """The programme a new subject or programme enrolment points to; missing -> 422."""
    programme = session.get(Programme, programme_id)
    if programme is None:
        detail = f"No programme with id {programme_id}."
        raise ApiError(ErrorType.UNKNOWN_PROGRAMME, 422, detail)
    return programme


def check_semester_number(programme: Programme, semester_number: int) -> None:
    """A semester number exists only inside its programme: 1 ... programme.semesters."""
    if semester_number > programme.semesters:
        detail = f"{programme.code} has semester numbers 1 to {programme.semesters}."
        errors = [{"field": "semester_number", "message": detail}]
        raise ApiError(ErrorType.VALIDATION_ERROR, 422, "One or more fields are invalid.", errors)


def commit(session: Session, value: str = "") -> None:
    """Commit; a known duplicate becomes 409, anything else is raised as it is.

    The database decides (unique index ignoring case), so two admins at the same time cannot
    both create BCS."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", "") or ""
        if isinstance(error.orig, UniqueViolation) and constraint in TAKEN:
            kind, detail = TAKEN[constraint]
            raise ApiError(kind, 409, detail.format(value)) from error
        raise


def page[T: Base](
    session: Session,
    model: type[T],
    order: InstrumentedAttribute,
    limit: int,
    offset: int,
    *conditions: ColumnElement[bool],
) -> tuple[Sequence[T], int]:
    """One page of rows sorted by `order` (then the primary key) and the total count for the same
    filter."""
    tiebreak = model.__mapper__.primary_key[0]
    where = and_(*conditions) if conditions else true()
    total = session.scalar(select(func.count()).select_from(model).where(where))
    rows = session.scalars(
        select(model).where(where).order_by(order, tiebreak).limit(limit).offset(offset)
    ).all()
    return rows, total
