import runpy
import uuid

import httpx
import pytest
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
    assert set(seed.teacher_ids("tok")) == {f"t{n}@example.org" for n in range(5)}


class Services:
    """auth-service and people-service as one mock: login, then the teacher list."""

    def __init__(self, login_status: int = 200, login_body=None) -> None:
        self.login_status = login_status
        self.login_body = {"access_token": "tok"} if login_body is None else login_body
        self.seen: list[tuple[str, str | None]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append((request.url.path, request.headers.get("authorization")))
        if request.url.path == "/login":
            return httpx.Response(self.login_status, json=self.login_body)
        item = {"id": str(uuid.uuid4()), "email": "irina.vasile@example.org"}
        return httpx.Response(200, json={"items": [item], "total": 1, "limit": 200, "offset": 0})


def patch_network(monkeypatch, services: Services) -> None:
    """Only while the seed runs: httpx.Client is shared with the token check of the app."""
    real = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real(**kw, transport=httpx.MockTransport(services))
    )
    monkeypatch.setenv("AUTH_ADMIN_EMAIL", "admin@uni.example")
    monkeypatch.setenv("AUTH_ADMIN_PASSWORD", "pw")


def test_seed_logs_in_and_asks_people_service_with_the_token(monkeypatch):
    services = Services()
    patch_network(monkeypatch, services)
    assert set(seed.teacher_ids(seed.admin_token())) == {"irina.vasile@example.org"}
    assert services.seen == [("/login", None), ("/teachers", "Bearer tok")]


@pytest.mark.parametrize(
    "services",
    [
        pytest.param(Services(login_status=401), id="wrong password"),
        pytest.param(Services(login_body={}), id="no access_token"),
        pytest.param(Services(login_body=["x"]), id="not an object"),
    ],
)
def test_a_failed_login_ends_the_job_well_with_no_classes(monkeypatch, services, client):
    """`python -m app.seed` skips the classes (exit 0) instead of failing the release."""
    with monkeypatch.context() as patch:
        patch_network(patch, services)
        runpy.run_module("app.seed", run_name="__main__")
    assert client.get("/rooms").json()["total"] == len(seed.ROOMS)
    assert client.get("/classes").json()["total"] == 0


def test_missing_admin_secret_skips_the_classes(monkeypatch, client):
    monkeypatch.delenv("AUTH_ADMIN_EMAIL", raising=False)
    runpy.run_module("app.seed", run_name="__main__")
    assert client.get("/classes").json()["total"] == 0
