"""Rooms, errors, readiness. Classes: test_classes.py."""

import uuid
from datetime import UTC, datetime

import pytest
from conftest import make_token

PROBLEM = "application/problem+json"


def parse_utc(value: str) -> datetime:
    assert value.endswith("Z"), value
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def room(client, **fields) -> dict:
    body = {"name": f"R-{uuid.uuid4().hex[:6]}", "building": "Main", "capacity": 30} | fields
    response = client.post("/rooms", json=body)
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
