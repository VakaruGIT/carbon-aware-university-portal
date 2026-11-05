import uuid
from datetime import UTC, datetime

import pytest

PROBLEM = "application/problem+json"
ANA = {"name": "Ana Popescu", "email": "Ana.Popescu@Example.Com", "group": "A1"}


def make(client, kind: str, **fields) -> dict:
    default = {"name": "Test Person", "email": f"{uuid.uuid4().hex[:8]}@example.com"}
    default["group" if kind == "students" else "department"] = "A1" if kind == "students" else "CS"
    response = client.post(f"/{kind}", json={**default, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def parse_utc(value: str) -> datetime:
    assert value.endswith("Z"), value
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def test_create_and_read_student(client):
    response = client.post("/students", json=ANA)
    assert response.status_code == 201
    student = response.json()

    assert response.headers["location"] == f"/students/{student['id']}"
    assert uuid.UUID(student["id"]).version == 4
    assert student["email"] == "ana.popescu@example.com"  # stored in lower case
    assert (student["name"], student["group"]) == ("Ana Popescu", "A1")
    assert parse_utc(student["created_at"]) <= parse_utc(student["updated_at"])

    assert client.get(f"/students/{student['id']}").json() == student


def test_create_and_read_teacher(client):
    teacher = make(client, "teachers", name="Dr. Ionescu", department="Physics")
    assert client.get(f"/teachers/{teacher['id']}").json() == teacher
    assert teacher["department"] == "Physics"


@pytest.mark.parametrize("kind", ["students", "teachers"])
def test_duplicate_email_is_409_in_any_case(client, kind):
    make(client, kind, email="same@example.com")
    field = "group" if kind == "students" else "department"
    response = client.post(
        f"/{kind}", json={"name": "Other", "email": "SAME@example.com", field: "X"}
    )

    assert response.status_code == 409
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert (body["type"], body["status"]) == ("email_taken", 409)
    assert "duplicate key" not in response.text and "constraint" not in response.text


def test_errors_use_problem_json_and_leak_nothing(client):
    missing = client.get(f"/students/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith(PROBLEM)
    assert missing.json()["type"] == "not_found"

    bad_id = client.get("/students/not-a-uuid")
    assert bad_id.status_code == 422
    assert bad_id.json()["type"] == "validation_error"
    assert bad_id.json()["errors"][0]["field"] == "student_id"

    invalid = client.post("/students", json={"name": "  ", "email": "nope", "group": "A1"})
    assert invalid.status_code == 422
    assert {e["field"] for e in invalid.json()["errors"]} == {"name", "email"}

    too_many = client.get("/students?limit=500")
    assert too_many.status_code == 422
    assert too_many.json()["errors"][0]["field"] == "limit"

    unknown_route = client.get("/nothing-here")
    assert unknown_route.status_code == 404
    assert unknown_route.headers["content-type"].startswith(PROBLEM)


def test_list_pages_filters_and_orders(client):
    created = [make(client, "students", group="A1" if i < 3 else "B2") for i in range(5)]

    page = client.get("/students?limit=2&offset=1").json()
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 1)
    assert [s["id"] for s in page["items"]] == [s["id"] for s in created[1:3]]  # oldest first

    only_b2 = client.get("/students?group=B2").json()
    assert only_b2["total"] == 2
    assert {s["group"] for s in only_b2["items"]} == {"B2"}

    assert client.get("/students?limit=50").json()["limit"] == 50
    assert client.get("/students").json()["limit"] == 50  # default


def test_patch_changes_only_the_sent_fields(client):
    student = make(client, "students", name="Before", group="A1")

    changed = client.patch(f"/students/{student['id']}", json={"group": "C3"}).json()

    assert (changed["name"], changed["group"], changed["email"]) == (
        "Before",
        "C3",
        student["email"],
    )
    assert parse_utc(changed["updated_at"]) > parse_utc(student["updated_at"])
    assert changed["created_at"] == student["created_at"]

    unchanged = client.patch(f"/students/{student['id']}", json={}).json()
    assert unchanged["group"] == "C3"


def test_patch_rejects_taken_email_and_nulls(client):
    first = make(client, "students", email="first@example.com")
    second = make(client, "students")

    taken = client.patch(f"/students/{second['id']}", json={"email": "FIRST@example.com"})
    assert taken.status_code == 409 and taken.json()["type"] == "email_taken"

    null = client.patch(f"/students/{first['id']}", json={"name": None})
    assert null.status_code == 422 and null.json()["type"] == "validation_error"


def test_delete_then_gone(client):
    student = make(client, "students")

    assert client.delete(f"/students/{student['id']}").status_code == 204
    assert client.get(f"/students/{student['id']}").status_code == 404
    assert client.delete(f"/students/{student['id']}").status_code == 404


def test_health_ready_and_metrics(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}

    student = make(client, "students")
    client.get(f"/students/{student['id']}")
    metrics = client.get("/metrics").text
    assert (
        'people_requests_total{method="GET",route="/students/{student_id}",status="200"}' in metrics
    )
    assert student["id"] not in metrics  # the route pattern, never the real id
    assert "people_up 1.0" in metrics


def test_database_outage_is_503_but_not_a_crash(client, monkeypatch):
    from app import db

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://people:x@127.0.0.1:1/people")
    db.get_engine.cache_clear()

    assert client.get("/health").status_code == 200  # liveness ignores the database
    for path in ("/ready", "/students"):
        response = client.get(path)
        assert response.status_code == 503
        assert response.headers["content-type"].startswith(PROBLEM)
        assert response.json()["type"] == "service_unavailable"
        assert "127.0.0.1" not in response.text  # no connection details
    assert "people_up 0.0" in client.get("/metrics").text


def test_malformed_json_is_400(client):
    response = client.post(
        "/students", content=b"{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["type"] == "malformed_request"


def test_unexpected_error_is_500_without_details_and_is_counted(client):
    from app.db import get_session
    from app.main import app

    def broken():
        raise RuntimeError("secret detail from the database layer")

    app.dependency_overrides[get_session] = broken
    try:
        response = client.get("/students")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["type"] == "internal_error"
    assert "secret" not in response.text and "RuntimeError" not in response.text
    assert 'route="/students",status="500"' in client.get("/metrics").text


def test_several_teachers_in_one_call(client):
    """Decision 035: the student pages ask for the names of all their teachers at once."""
    first, second, _ = (make(client, "teachers") for _ in range(3))
    page = client.get("/teachers", params=[("id", first["id"]), ("id", second["id"])]).json()
    assert page["total"] == 2
    assert {t["id"] for t in page["items"]} == {first["id"], second["id"]}
    params = [("id", str(uuid.uuid4())) for _ in range(51)]
    response = client.get("/teachers", params=params)
    assert (response.status_code, response.json()["type"]) == (422, "validation_error")
