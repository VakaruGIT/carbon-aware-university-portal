import uuid

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import seed
from app.db import get_engine

TEACHERS = {
    email: uuid.uuid4() for email in {c[1] for c in seed.CLASSES}
}  # the demo teachers people-service has


def run(teachers) -> dict[str, int]:
    with Session(get_engine()) as session:
        return seed.seed(session, teachers)


def test_seed_twice_leaves_the_same_rows_and_keeps_edits(client):
    first = run(TEACHERS)
    assert first == {"rooms": len(seed.ROOMS), "classes": len(seed.CLASSES)}
    with get_engine().begin() as connection:
        connection.execute(text("update rooms set capacity = 7 where name = 'A101'"))
        connection.execute(text("update classes set weekday = 'sunday' where name = 'Calculus'"))
    assert run(TEACHERS) == {"rooms": 0, "classes": 0}
    assert client.get("/rooms").json()["total"] == len(seed.ROOMS)
    assert client.get("/classes", params={"weekday": "sunday"}).json()["total"] == 1
    rooms = {r["name"]: r for r in client.get("/rooms").json()["items"]}
    assert rooms["A101"]["capacity"] == 7


def test_without_people_service_only_rooms_are_added(client):
    assert run(None) == {"rooms": len(seed.ROOMS), "classes": 0}


def test_teacher_ids_reads_every_page(monkeypatch):
    items = [{"id": str(uuid.uuid4()), "email": f"T{n}@Example.org"} for n in range(5)]

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        return httpx.Response(
            200,
            json={"items": items[offset : offset + 2], "total": 5, "limit": 2, "offset": offset},
        )

    real = httpx.Client
    monkeypatch.setattr(
        seed.httpx, "Client", lambda **kw: real(**kw, transport=httpx.MockTransport(handler))
    )
    assert set(seed.teacher_ids()) == {f"t{n}@example.org" for n in range(5)}
