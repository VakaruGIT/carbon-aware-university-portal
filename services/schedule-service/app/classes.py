"""Routes for /classes (decision 017, 021). Docs: services/schedule-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import WRITERS, Principal, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Class, Room, Weekday
from app.people_client import check_teacher
from app.schemas import ClassIn, ClassOut, ClassPatch, Page, class_out

router = APIRouter(prefix="/classes", tags=["classes"])


def unknown_room(room_id: uuid.UUID) -> ApiError:
    return ApiError(ErrorType.UNKNOWN_ROOM, 422, f"No room with id {room_id}.")


@router.get("", response_model=Page[ClassOut], dependencies=[Depends(require_login)])
def list_classes(
    session: SessionDep,
    teacher_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    weekday: Weekday | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = []
    if teacher_id is not None:
        conditions.append(Class.teacher_id == teacher_id)
    if room_id is not None:
        conditions.append(Class.room_id == room_id)
    if weekday is not None:
        conditions.append(Class.weekday == weekday)
    rows, total = page(session, Class, limit, offset, *conditions)
    return Page(items=[class_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=ClassOut, status_code=201)
def create_class(
    body: ClassIn,
    response: Response,
    session: SessionDep,
    user: Annotated[Principal, Depends(WRITERS)],
):
    # Teacher first: no database connection is held while we wait for people-service.
    check_teacher(body.teacher_id, user.token)
    if session.get(Room, body.room_id) is None:
        raise unknown_room(body.room_id)
    row = Class(
        name=body.name,
        teacher_id=body.teacher_id,
        room_id=body.room_id,
        weekday=body.weekday,
        start_time=body.start_time,
        end_time=body.end_time,
    )
    session.add(row)
    commit(session, on_foreign_key=unknown_room(body.room_id))
    response.headers["Location"] = f"/classes/{row.id}"
    return class_out(row)


@router.get("/{class_id}", response_model=ClassOut, dependencies=[Depends(require_login)])
def read_class(class_id: uuid.UUID, session: SessionDep):
    return class_out(get_or_404(session, Class, class_id, "class"))


@router.patch("/{class_id}", response_model=ClassOut)
def change_class(
    class_id: uuid.UUID,
    body: ClassPatch,
    session: SessionDep,
    user: Annotated[Principal, Depends(WRITERS)],
):
    # not model_dump(): it would turn the times into "HH:MM" strings
    changes = {field: getattr(body, field) for field in body.model_fields_set}
    if "teacher_id" in changes:  # before any query: no connection held during the HTTP call
        check_teacher(changes["teacher_id"], user.token)
    row = get_or_404(session, Class, class_id, "class")
    start = changes.get("start_time", row.start_time)
    end = changes.get("end_time", row.end_time)
    if end <= start:
        fields = [{"field": "end_time", "message": "end_time must be after start_time"}]
        raise ApiError(ErrorType.VALIDATION_ERROR, 422, "One or more fields are invalid.", fields)
    if "room_id" in changes and session.get(Room, changes["room_id"]) is None:
        raise unknown_room(changes["room_id"])
    for field, value in changes.items():
        setattr(row, field, value)
    commit(session, on_foreign_key=unknown_room(changes.get("room_id", row.room_id)))
    session.refresh(row)  # updated_at is set by the database
    return class_out(row)


@router.delete("/{class_id}", status_code=204, dependencies=[Depends(WRITERS)])
def delete_class(class_id: uuid.UUID, session: SessionDep):
    session.delete(get_or_404(session, Class, class_id, "class"))
    session.commit()
    return Response(status_code=204)
