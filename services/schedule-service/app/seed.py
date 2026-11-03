"""Demo data: python -m app.seed. Adds the missing rooms and classes, so it can run on every
upgrade and never overwrites edits. The classes need the demo teachers from people-service
(matched by e-mail); if auth-service or people-service cannot be asked they are skipped."""

import os
import uuid
from datetime import time

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.db import get_engine
from app.models import Class, Room, Weekday

ROOMS = [
    ("A101", "Main building", 60),
    ("A102", "Main building", 30),
    ("B201", "Science building", 120),
    ("Lab 1", "Science building", 24),
]
# (class, teacher e-mail from the people-service demo data, room, weekday, start, end)
CLASSES = [
    ("Distributed Systems", "irina.vasile@example.org", "A101", Weekday.MONDAY, (10, 0), (11, 30)),
    ("Algorithms", "irina.vasile@example.org", "A102", Weekday.WEDNESDAY, (8, 0), (9, 30)),
    ("Mechanics", "victor.matei@example.org", "B201", Weekday.TUESDAY, (12, 0), (13, 30)),
    ("Calculus", "sofia.neagu@example.org", "A101", Weekday.THURSDAY, (14, 0), (15, 30)),
    ("Physics Lab", "victor.matei@example.org", "Lab 1", Weekday.FRIDAY, (9, 0), (11, 0)),
]


def admin_token() -> str:
    """Access token of the first admin (Secret `auth-admin`, decision 024): the teacher list of
    people-service needs a login. Raises KeyError when the Secret is not mounted."""
    credentials = {
        "email": os.environ["AUTH_ADMIN_EMAIL"],
        "password": os.environ["AUTH_ADMIN_PASSWORD"],
    }
    with httpx.Client(base_url=config.auth_service_url(), timeout=config.auth_timeout()) as client:
        response = client.post("/login", json=credentials).raise_for_status()
    return response.json()["access_token"]


def teacher_ids(token: str) -> dict[str, uuid.UUID]:
    """E-mail -> id of every teacher in people-service (it has no e-mail filter)."""
    found: dict[str, uuid.UUID] = {}
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(
        base_url=config.people_service_url(), timeout=config.people_timeout(), headers=headers
    ) as c:
        offset = 0
        while True:
            body = c.get("/teachers", params={"limit": 200, "offset": offset}).raise_for_status()
            page = body.json()
            found.update({t["email"].lower(): uuid.UUID(t["id"]) for t in page["items"]})
            offset += page["limit"]
            if offset >= page["total"]:
                return found


def seed(session: Session, teachers: dict[str, uuid.UUID] | None) -> dict[str, int]:
    """Add the missing demo rows; returns how many were added per table. `teachers` is None
    when people-service could not be asked: then no class is added."""
    added = {"rooms": 0, "classes": 0}
    for name, building, capacity in ROOMS:
        if session.scalar(select(Room.id).where(func.lower(Room.name) == name.lower())) is None:
            session.add(Room(name=name, building=building, capacity=capacity))
            added["rooms"] += 1
    session.commit()
    for name, email, room_name, weekday, start, end in CLASSES if teachers else []:
        teacher_id = teachers.get(email)
        room_id = session.scalar(select(Room.id).where(func.lower(Room.name) == room_name.lower()))
        exists = session.scalar(select(Class.id).where(Class.name == name))
        if teacher_id is None or room_id is None or exists is not None:
            continue
        session.add(
            Class(
                name=name,
                teacher_id=teacher_id,
                room_id=room_id,
                weekday=weekday,
                start_time=time(*start),
                end_time=time(*end),
            )
        )
        added["classes"] += 1
    session.commit()
    return added


if __name__ == "__main__":
    try:
        teachers = teacher_ids(admin_token())
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        # the Job must still end well: rooms are seeded, the classes come with a later upgrade
        print(f"teachers not available ({error.__class__.__name__}): classes skipped")
        teachers = None
    with Session(get_engine()) as session:
        print(f"seeded: {seed(session, teachers)}")
