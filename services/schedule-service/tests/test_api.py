import uuid
from datetime import UTC, datetime

import httpx
import pytest
from conftest import make_token

from app import people_client

PROBLEM = "application/problem+json"
TEACHER = str(uuid.uuid4())


class FakePeople:
    """Stands in for people-service: knows the teachers in `known`, or fails on demand."""

    def __init__(self) -> None:
        self.known = {TEACHER}
        self.status: int | None = None  # force this answer for every call
        self.error: Exception | None = None  # raise this instead of answering
        self.calls: list[str] = []
        self.tokens: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request.url.path)
        self.tokens.append(request.headers.get("authorization"))
        if self.error:
            raise self.error
        if self.status:
            return httpx.Response(self.status)
        teacher_id = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(200 if teacher_id in self.known else 404)


@pytest.fixture
def people(monkeypatch):
    fake = FakePeople()
    monkeypatch.setattr(people_client, "TRANSPORT", httpx.MockTransport(fake))
    return fake


def parse_utc(value: str) -> datetime:
    assert value.endswith("Z"), value
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def room(client, **fields) -> dict:
    body = {"name": f"R-{uuid.uuid4().hex[:6]}", "building": "Main", "capacity": 30} | fields
    response = client.post("/rooms", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def class_body(room_id: str, **fields) -> dict:
    return {
        "name": "Distributed Systems",
        "teacher_id": TEACHER,
        "room_id": room_id,
        "weekday": "monday",
        "start_time": "10:00",
        "end_time": "11:30",
    } | fields


def make_class(client, room_id: str, **fields) -> dict:
    response = client.post("/classes", json=class_body(room_id, **fields))
    assert response.status_code == 201, response.text
    return response.json()


def assert_problem(response, status: int, kind: str) -> dict:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["type"] == kind
    return body


def test_create_and_read_room(client):
    response = client.post("/rooms", json={"name": " A101 ", "building": "Main", "capacity": 40})
    assert response.status_code == 201
    created = response.json()
    assert response.headers["location"] == f"/rooms/{created['id']}"
    assert uuid.UUID(created["id"]).version == 4
    assert (created["name"], created["capacity"]) == ("A101", 40)
    assert parse_utc(created["created_at"]) <= parse_utc(created["updated_at"])
    assert client.get(f"/rooms/{created['id']}").json() == created


def test_room_capacity_must_be_positive(client):
    for capacity in (0, -1):
        body = {"name": "X", "building": "Main", "capacity": capacity}
        error = assert_problem(client.post("/rooms", json=body), 422, "validation_error")
        assert error["errors"][0]["field"] == "capacity"
    assert client.get("/rooms").json()["total"] == 0


def test_room_name_is_unique_ignoring_case(client):
    room(client, name="A101")
    body = {"name": "a101", "building": "Other", "capacity": 5}
    assert_problem(client.post("/rooms", json=body), 409, "room_name_taken")


def test_create_and_read_class(client, people):
    r = room(client)
    response = client.post("/classes", json=class_body(r["id"]))
    assert response.status_code == 201
    created = response.json()
    assert response.headers["location"] == f"/classes/{created['id']}"
    assert (created["weekday"], created["start_time"], created["end_time"]) == (
        "monday",
        "10:00",
        "11:30",
    )
    assert created["teacher_id"] == TEACHER and created["room_id"] == r["id"]
    assert client.get(f"/classes/{created['id']}").json() == created
    assert people.calls == [f"/teachers/{TEACHER}"]


def test_class_end_must_be_after_start_and_weekday_valid(client, people):
    r = room(client)
    for fields in (
        {"start_time": "11:00", "end_time": "10:00"},
        {"start_time": "10:00", "end_time": "10:00"},
        {"weekday": "Monday"},
        {"start_time": "10:00:30"},
        {"end_time": "11:00Z"},
        {"start_time": "10:00+02:00", "end_time": "11:00+01:00"},
    ):
        response = client.post("/classes", json=class_body(r["id"], **fields))
        assert_problem(response, 422, "validation_error")
    assert client.get("/classes").json()["total"] == 0


def test_unknown_teacher_is_422_and_nothing_is_saved(client, people):
    r = room(client)
    body = class_body(r["id"], teacher_id=str(uuid.uuid4()))
    assert_problem(client.post("/classes", json=body), 422, "unknown_teacher")
    assert client.get("/classes").json()["total"] == 0


def test_validation_errors_name_the_field(client, people):
    r = room(client)
    late = class_body(r["id"], start_time="11:00", end_time="10:00")
    error = assert_problem(client.post("/classes", json=late), 422, "validation_error")
    assert [e["field"] for e in error["errors"]] == ["end_time"]
    created = make_class(client, r["id"])
    error = assert_problem(
        client.patch(f"/classes/{created['id']}", json={"name": None}), 422, "validation_error"
    )
    assert [e["field"] for e in error["errors"]] == ["name"]
    error = assert_problem(
        client.patch(f"/classes/{created['id']}", json={"start_time": "12:00"}),
        422,
        "validation_error",
    )
    assert error["errors"][0]["field"] == "end_time"


def test_database_check_failure_is_422_not_500(client):
    """Two PATCHes can race past the end-after-start check; the database CHECK then fires and
    commit() must turn it into 422 (a room with capacity 0 trips the same path)."""
    from sqlalchemy.orm import Session

    from app.crud import commit
    from app.db import get_engine
    from app.errors import ApiError
    from app.models import Room

    with Session(get_engine()) as session:
        session.add(Room(name="Broken", building="Main", capacity=0))
        with pytest.raises(ApiError) as caught:
            commit(session)
    assert (caught.value.status, caught.value.type) == (422, "validation_error")


@pytest.mark.parametrize(
    "failure",
    [
        {"error": httpx.ConnectError("down")},
        {"error": httpx.ReadTimeout("slow")},
        {"status": 503},
        {"status": 500},
    ],
)
def test_people_service_down_is_503_and_nothing_is_saved(client, people, failure):
    r = room(client)
    for name, value in failure.items():
        setattr(people, name, value)
    body = assert_problem(
        client.post("/classes", json=class_body(r["id"])), 503, "service_unavailable"
    )
    assert "down" not in body["detail"] and "slow" not in body["detail"]
    assert client.get("/classes").json()["total"] == 0


def test_unknown_room_is_422(client, people):
    body = class_body(str(uuid.uuid4()))
    assert_problem(client.post("/classes", json=body), 422, "unknown_room")


def test_reading_classes_does_not_need_people_service(client, people):
    r = room(client)
    created = make_class(client, r["id"])
    people.calls.clear()
    people.error = httpx.ConnectError("down")
    assert client.get("/classes").json()["total"] == 1
    assert client.get(f"/classes/{created['id']}").status_code == 200
    assert client.delete(f"/classes/{created['id']}").status_code == 204
    assert people.calls == []


def test_room_in_use_cannot_be_deleted(client, people):
    r = room(client)
    created = make_class(client, r["id"])
    assert_problem(client.delete(f"/rooms/{r['id']}"), 409, "room_in_use")
    assert client.get(f"/rooms/{r['id']}").status_code == 200
    client.delete(f"/classes/{created['id']}")
    assert client.delete(f"/rooms/{r['id']}").status_code == 204
    assert client.get(f"/rooms/{r['id']}").status_code == 404


def test_list_limit_offset_total_and_filters(client, people):
    first, second = room(client, building="North"), room(client, building="South")
    make_class(client, first["id"], weekday="monday")
    make_class(client, first["id"], weekday="tuesday")
    make_class(client, second["id"], weekday="tuesday")

    page = client.get("/classes", params={"limit": 2}).json()
    assert (page["total"], len(page["items"]), page["limit"], page["offset"]) == (3, 2, 2, 0)
    rest = client.get("/classes", params={"limit": 2, "offset": 2}).json()
    assert len(rest["items"]) == 1
    ids = [c["id"] for c in page["items"] + rest["items"]]
    assert len(set(ids)) == 3

    assert client.get("/classes", params={"weekday": "tuesday"}).json()["total"] == 2
    assert client.get("/classes", params={"room_id": second["id"]}).json()["total"] == 1
    assert client.get("/classes", params={"teacher_id": TEACHER}).json()["total"] == 3
    assert client.get("/classes", params={"teacher_id": str(uuid.uuid4())}).json()["total"] == 0
    assert client.get("/rooms", params={"building": "North"}).json()["total"] == 1
    assert_problem(client.get("/classes", params={"limit": 500}), 422, "validation_error")
    assert_problem(client.get("/classes", params={"weekday": "funday"}), 422, "validation_error")


def test_patch_class_changes_only_sent_fields_and_rechecks_teacher(client, people):
    r = room(client)
    created = make_class(client, r["id"])
    people.calls.clear()

    changed = client.patch(f"/classes/{created['id']}", json={"name": "Networks"}).json()
    assert changed["name"] == "Networks"
    assert changed["weekday"] == "monday" and changed["teacher_id"] == TEACHER
    assert parse_utc(changed["updated_at"]) > parse_utc(created["updated_at"])
    assert people.calls == []  # teacher unchanged: no call

    other = str(uuid.uuid4())
    response = client.patch(f"/classes/{created['id']}", json={"teacher_id": other})
    assert_problem(response, 422, "unknown_teacher")
    people.known.add(other)
    assert client.patch(f"/classes/{created['id']}", json={"teacher_id": other}).status_code == 200
    assert people.calls == [f"/teachers/{other}"] * 2

    response = client.patch(f"/classes/{created['id']}", json={"end_time": "09:00"})
    assert_problem(response, 422, "validation_error")
    response = client.patch(f"/classes/{created['id']}", json={"room_id": str(uuid.uuid4())})
    assert_problem(response, 422, "unknown_room")
    assert_problem(
        client.patch(f"/classes/{created['id']}", json={"name": None}), 422, "validation_error"
    )


def test_patch_room_and_taken_name(client):
    a, b = room(client, name="A"), room(client, name="B")
    changed = client.patch(f"/rooms/{a['id']}", json={"capacity": 99}).json()
    assert (changed["capacity"], changed["name"]) == (99, "A")
    assert_problem(client.patch(f"/rooms/{b['id']}", json={"name": "a"}), 409, "room_name_taken")
    assert_problem(client.patch(f"/rooms/{a['id']}", json={"capacity": 0}), 422, "validation_error")


def test_error_shape(client):
    missing = str(uuid.uuid4())
    assert_problem(client.get(f"/rooms/{missing}"), 404, "not_found")
    assert_problem(client.get(f"/classes/{missing}"), 404, "not_found")
    assert_problem(client.get("/rooms/not-a-uuid"), 422, "validation_error")
    bad = client.post("/rooms", content=b"{oops", headers={"content-type": "application/json"})
    assert_problem(bad, 400, "malformed_request")
    assert_problem(client.delete(f"/classes/{missing}"), 404, "not_found")
    for response in (client.get("/rooms/not-a-uuid"), bad):
        assert "select" not in response.text.lower() and "psycopg" not in response.text.lower()


def test_ready_and_unexpected_error(client, monkeypatch):
    assert client.get("/ready").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}

    from app import rooms

    def boom(*args, **kwargs):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(rooms, "page", boom)
    response = client.get("/rooms")
    body = assert_problem(response, 500, "internal_error")
    assert "secret" not in response.text and "internals" not in body["detail"]
    assert 'schedule_requests_total{method="GET",route="/rooms",status="500"}' in (
        client.get("/metrics").text
    )


def test_ready_is_503_when_database_is_down(monkeypatch, auth_service):
    from fastapi.testclient import TestClient

    from app import db
    from app.main import app

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    db.get_engine.cache_clear()
    try:
        plain = TestClient(app, raise_server_exceptions=False)
        plain.headers["Authorization"] = f"Bearer {make_token('admin')}"
        assert_problem(plain.get("/ready"), 503, "service_unavailable")
        assert_problem(plain.get("/rooms"), 503, "service_unavailable")
        assert plain.get("/health").status_code == 200
    finally:
        db.get_engine.cache_clear()


def test_the_callers_token_goes_to_people_service_and_is_not_logged(client, people, caplog):
    token = make_token("teacher")
    people.status = 500  # a failing check logs a warning; it must not contain the token
    body = class_body(room(client)["id"])
    with caplog.at_level("DEBUG"):
        response = client.post("/classes", json=body, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503
    assert people.tokens == [f"Bearer {token}"]
    assert token not in caplog.text and token not in response.text


def test_token_refused_by_people_service_is_401_not_503(client, people):
    """The user must log in again; a 503 would make the UI retry for nothing."""
    people.status = 401
    response = client.post("/classes", json=class_body(room(client)["id"]))
    assert_problem(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"
