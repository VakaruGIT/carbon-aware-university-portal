"""Routes for /rooms (decision 017). Docs: services/schedule-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import WRITERS, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Room
from app.schemas import Page, RoomIn, RoomOut, RoomPatch, room_out

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.get("", response_model=Page[RoomOut], dependencies=[Depends(require_login)])
def list_rooms(
    session: SessionDep,
    building: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = [Room.building == building] if building is not None else []
    rows, total = page(session, Room, limit, offset, *conditions)
    return Page(items=[room_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=RoomOut, status_code=201, dependencies=[Depends(WRITERS)])
def create_room(body: RoomIn, response: Response, session: SessionDep):
    room = Room(name=body.name, building=body.building, capacity=body.capacity)
    session.add(room)
    commit(session)
    response.headers["Location"] = f"/rooms/{room.id}"
    return room_out(room)


@router.get("/{room_id}", response_model=RoomOut, dependencies=[Depends(require_login)])
def read_room(room_id: uuid.UUID, session: SessionDep):
    return room_out(get_or_404(session, Room, room_id, "room"))


@router.patch("/{room_id}", response_model=RoomOut, dependencies=[Depends(WRITERS)])
def change_room(room_id: uuid.UUID, body: RoomPatch, session: SessionDep):
    room = get_or_404(session, Room, room_id, "room")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(room, field, value)
    commit(session)
    session.refresh(room)  # updated_at is set by the database
    return room_out(room)


@router.delete("/{room_id}", status_code=204, dependencies=[Depends(WRITERS)])
def delete_room(room_id: uuid.UUID, session: SessionDep):
    room = get_or_404(session, Room, room_id, "room")
    session.delete(room)
    in_use = ApiError(ErrorType.ROOM_IN_USE, 409, "A class still uses this room.")
    commit(session, on_foreign_key=in_use)
    return Response(status_code=204)
