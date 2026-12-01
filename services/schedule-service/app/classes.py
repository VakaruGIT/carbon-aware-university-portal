"""Routes for /classes (decisions 017, 032). Docs: services/schedule-service/README.md -> API."""

import uuid
from datetime import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from app.auth import ADMINS, WRITERS, Principal, check_teaches, require_login
from app.crud import commit, get_or_404, page
from app.curriculum_client import get_course
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Class, Room, Weekday
from app.schemas import ClassIn, ClassOut, ClassPatch, Page, class_out

router = APIRouter(prefix="/classes", tags=["classes"])
Writer = Annotated[Principal, Depends(WRITERS)]


def unknown_room(room_id: uuid.UUID) -> ApiError:
    return ApiError(ErrorType.UNKNOWN_ROOM, 422, f"No room with id {room_id}.")


def check_free(session: Session, row: Class) -> None:
    """Refuse a class that overlaps another class of its semester on its weekday in the same room
    (409 room_busy, checked first) or with the same teacher (409 teacher_busy).

    A transaction lock per semester comes first: two writes at the same moment would otherwise
    both find no overlap and both save. The second one waits here until the first has committed,
    then sees it. Writes of other semesters do not wait."""
    session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(str(row.semester_id), 0)))
    )
    clashes = session.scalars(
        select(Class).where(
            Class.semester_id == row.semester_id,
            Class.weekday == row.weekday,
            Class.start_time < row.end_time,  # touching times (11:00 / 11:00) do not overlap
            Class.end_time > row.start_time,
            Class.id != row.id if row.id is not None else true(),  # not itself on PATCH
            or_(Class.room_id == row.room_id, Class.teacher_id == row.teacher_id),
        )
    ).all()
    for kind, field, what in (
        (ErrorType.ROOM_BUSY, "room_id", "The room"),
        (ErrorType.TEACHER_BUSY, "teacher_id", "The teacher"),
    ):
        other = next((c for c in clashes if getattr(c, field) == getattr(row, field)), None)
        if other is not None:
            detail = (
                f"{what} already has class {other.id} on {other.weekday} from "
                f"{other.start_time:%H:%M} to {other.end_time:%H:%M} in this semester."
            )
            raise ApiError(kind, 409, detail)


@router.get("", response_model=Page[ClassOut], dependencies=[Depends(require_login)])
def list_classes(
    session: SessionDep,
    # Repeat it for several courses (?course_id=a&course_id=b), at most 50 (decision 035).
    course_id: Annotated[list[uuid.UUID] | None, Query(max_length=50)] = None,
    semester_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    weekday: Weekday | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    filters = {
        Class.semester_id: semester_id,
        Class.teacher_id: teacher_id,
        Class.room_id: room_id,
        Class.weekday: weekday,
    }
    conditions = [column == value for column, value in filters.items() if value is not None]
    if course_id:
        conditions.append(Class.course_id.in_(course_id))
    rows, total = page(session, Class, limit, offset, *conditions)
    return Page(items=[class_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=ClassOut, status_code=201)
def create_class(body: ClassIn, response: Response, session: SessionDep, user: Writer):
    # Course first: no database connection is held while we wait for curriculum-service.
    course = get_course(body.course_id, user.token)
    check_teaches(user, course.teacher_id)
    if session.get(Room, body.room_id) is None:
        raise unknown_room(body.room_id)
    row = Class(
        course_id=course.id,
        semester_id=course.semester_id,
        teacher_id=course.teacher_id,
        room_id=body.room_id,
        weekday=body.weekday,
        start_time=body.start_time,
        end_time=body.end_time,
    )
    check_free(session, row)
    session.add(row)
    commit(session, on_foreign_key=unknown_room(body.room_id))
    response.headers["Location"] = f"/classes/{row.id}"
    return class_out(row)


@router.get("/{class_id}", response_model=ClassOut, dependencies=[Depends(require_login)])
def read_class(class_id: uuid.UUID, session: SessionDep):
    return class_out(get_or_404(session, Class, class_id, "class"))


@router.patch("/{class_id}", response_model=ClassOut)
def change_class(class_id: uuid.UUID, body: ClassPatch, session: SessionDep, user: Writer):
    """Room, weekday and times; no other service is asked (the course does not change)."""
    # not model_dump(): it would turn the times into "HH:MM" strings
    changes = {field: getattr(body, field) for field in body.model_fields_set}
    row = get_or_404(session, Class, class_id, "class")
    check_teaches(user, row.teacher_id)
    start: time = changes.get("start_time", row.start_time)
    end: time = changes.get("end_time", row.end_time)
    if end <= start:
        fields = [{"field": "end_time", "message": "end_time must be after start_time"}]
        raise ApiError(ErrorType.VALIDATION_ERROR, 422, "One or more fields are invalid.", fields)
    if "room_id" in changes and session.get(Room, changes["room_id"]) is None:
        raise unknown_room(changes["room_id"])
    with session.no_autoflush:  # the overlap query must not save the change before it is checked
        for field, value in changes.items():
            setattr(row, field, value)
        check_free(session, row)
    commit(session, on_foreign_key=unknown_room(changes.get("room_id", row.room_id)))
    session.refresh(row)  # updated_at is set by the database
    return class_out(row)


@router.delete("/{class_id}", status_code=204, dependencies=[Depends(ADMINS)])
def delete_class(class_id: uuid.UUID, session: SessionDep):
    session.delete(get_or_404(session, Class, class_id, "class"))
    session.commit()
    return Response(status_code=204)
