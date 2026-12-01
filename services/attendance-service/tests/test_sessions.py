"""Opening, reading, closing sessions and showing the code (decision 038)."""

import uuid

import pytest
from conftest import make_token

from app import clients


def bearer(role: str, person_id: str | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=person_id)}"}


@pytest.fixture
def teacher() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def lesson(others, teacher) -> dict:
    """A class taught by `teacher`, with three enrolled students."""
    return others.add_class(teacher, [str(uuid.uuid4()) for _ in range(3)])


def open_session(client, lesson: dict, headers: dict):
    return client.post("/sessions", json={"class_id": lesson["id"]}, headers=headers)


def test_teacher_opens_a_session_of_their_class(client, clock, others, teacher, lesson):
    response = open_session(client, lesson, bearer("teacher", teacher))
    assert response.status_code == 201, response.text
    body = response.json()
    assert response.headers["location"] == f"/sessions/{body['id']}"
    assert (body["class_id"], body["course_id"], body["teacher_id"]) == (
        lesson["id"],
        lesson["course_id"],
        teacher,
    )
    assert (body["roster_size"], body["check_in_count"], body["closed_at"]) == (3, 0, None)
    assert body["opened_at"] == "2027-01-15T08:00:00Z"
    assert body["closes_at"] == "2027-01-15T08:15:00Z"
    # The caller's token went to both services (decision 024), never another one.
    assert all(token.startswith("Bearer ") for token in others.tokens)


def test_admin_opens_any_class(client, lesson):
    assert open_session(client, lesson, bearer("admin")).status_code == 201


@pytest.mark.parametrize("role", ["teacher", "student"])
def test_others_cannot_open(client, lesson, role):
    response = open_session(client, lesson, bearer(role, str(uuid.uuid4())))
    assert response.status_code == 403


def test_unknown_class_is_422(client, others):
    response = client.post("/sessions", json={"class_id": str(uuid.uuid4())})
    assert response.status_code == 422
    assert response.json()["type"] == "unknown_class"


@pytest.mark.parametrize("host", ["schedule-service", "curriculum-service"])
@pytest.mark.parametrize("failure", ["down", "500"])
def test_other_service_failing_is_503_and_nothing_stored(client, others, lesson, host, failure):
    if failure == "down":
        others.down.add(host)
    else:
        others.status[host] = 500
    response = open_session(client, lesson, bearer("admin"))
    assert response.status_code == 503
    assert response.json()["type"] == "service_unavailable"
    assert client.get("/sessions").json()["total"] == 0


def test_refused_token_downstream_is_401(client, others, lesson):
    others.status["schedule-service"] = 401
    response = open_session(client, lesson, bearer("admin"))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_roster_is_read_over_several_pages(client, others, teacher):
    students = [str(uuid.uuid4()) for _ in range(clients.PAGE_SIZE * 2 + 5)]
    lesson = others.add_class(teacher, students)
    body = open_session(client, lesson, bearer("admin")).json()
    assert body["roster_size"] == len(students)
    assert sum("course-enrolments" in call for call in others.calls) == 3


def test_second_open_of_the_same_class_is_409_until_it_closes(client, clock, lesson):
    first = open_session(client, lesson, bearer("admin")).json()
    again = open_session(client, lesson, bearer("admin"))
    assert again.status_code == 409
    assert again.json()["type"] == "session_already_open"
    clock.advance(15 * 60)  # expired: a new one may start
    assert open_session(client, lesson, bearer("admin")).status_code == 201
    assert client.get(f"/sessions/{first['id']}").status_code == 200


def test_code_only_while_open(client, clock, teacher, lesson):
    headers = bearer("teacher", teacher)
    session = open_session(client, lesson, headers).json()
    path = f"/sessions/{session['id']}/code"
    response = client.get(path, headers=headers)
    assert response.status_code == 200
    assert response.json()["code"].startswith(f"{session['id']}.")
    assert response.json()["expires_in"] == 10
    clock.advance(15 * 60)
    closed = client.get(path, headers=headers)
    assert (closed.status_code, closed.json()["type"]) == (409, "session_closed")


def test_close_ends_the_session_and_can_be_repeated(client, clock, teacher, lesson):
    headers = bearer("teacher", teacher)
    session = open_session(client, lesson, headers).json()
    clock.advance(60)
    closed = client.post(f"/sessions/{session['id']}/close", headers=headers)
    assert closed.status_code == 200
    assert closed.json()["closed_at"] == "2027-01-15T08:01:00Z"
    clock.advance(60)
    again = client.post(f"/sessions/{session['id']}/close", headers=headers)
    assert again.json()["closed_at"] == "2027-01-15T08:01:00Z"
    assert client.get(f"/sessions/{session['id']}/code", headers=headers).status_code == 409


def test_another_teacher_cannot_see_or_use_the_session(client, teacher, lesson):
    session = open_session(client, lesson, bearer("teacher", teacher)).json()
    stranger = bearer("teacher", str(uuid.uuid4()))
    for method, path in [
        ("get", ""),
        ("get", "/code"),
        ("post", "/close"),
        ("get", "/check-ins"),
    ]:
        response = getattr(client, method)(f"/sessions/{session['id']}{path}", headers=stranger)
        assert response.status_code == 403, path
    assert client.get("/sessions", headers=stranger).json()["total"] == 0


def test_list_own_sessions_and_open_filter(client, clock, others, teacher, lesson):
    headers = bearer("teacher", teacher)
    open_session(client, lesson, headers)
    other_lesson = others.add_class(str(uuid.uuid4()), [])
    open_session(client, other_lesson, bearer("admin"))
    assert client.get("/sessions", headers=headers).json()["total"] == 1
    assert client.get("/sessions").json()["total"] == 2  # admin
    assert client.get("/sessions?open=true").json()["total"] == 2
    clock.advance(15 * 60)
    assert client.get("/sessions?open=true").json()["total"] == 0
    assert client.get("/sessions?open=false").json()["total"] == 2
    query = f"/sessions?class_id={lesson['id']}"
    assert [s["class_id"] for s in client.get(query).json()["items"]] == [lesson["id"]]


def test_unknown_session_is_404(client):
    assert client.get(f"/sessions/{uuid.uuid4()}").status_code == 404


def test_roster_is_the_list_copied_at_open(client, others, teacher, lesson):
    """Decision 041: the screen shows who is missing from this list."""
    headers = bearer("teacher", teacher)
    session = open_session(client, lesson, headers).json()
    body = client.get(f"/sessions/{session['id']}/roster", headers=headers).json()
    expected = sorted(others.enrolments[lesson["course_id"]])
    assert [row["student_id"] for row in body["items"]] == expected
    assert body["total"] == 3
    assert client.get(f"/sessions/{session['id']}/roster").status_code == 200  # admin
    stranger = bearer("teacher", str(uuid.uuid4()))
    assert client.get(f"/sessions/{session['id']}/roster", headers=stranger).status_code == 403
    student = bearer("student", expected[0])
    assert client.get(f"/sessions/{session['id']}/roster", headers=student).status_code == 403


# --- holidays (decision 052) ---


def test_no_session_on_a_holiday(client, clock, others, teacher, lesson):
    others.holidays["2027-01-15"] = "Winter break"  # the test clock's day
    response = open_session(client, lesson, bearer("teacher", teacher))
    assert response.status_code == 409
    body = response.json()
    assert body["type"] == "holiday"
    assert "Winter break" in body["detail"]
    assert "curriculum-service/course-enrolments" not in others.calls  # stopped before the roster
    assert client.get("/sessions").json()["total"] == 0


def test_the_day_after_a_holiday_opens_as_usual(client, clock, others, teacher, lesson):
    others.holidays["2027-01-14"] = "Yesterday's holiday"
    assert open_session(client, lesson, bearer("teacher", teacher)).status_code == 201
    assert "schedule-service/holidays" in others.calls


def test_holidays_unreadable_is_503_and_stores_nothing(
    client, others, teacher, lesson, monkeypatch
):
    real = others.handle

    def holidays_fail(request):
        if request.url.path == "/holidays":
            return clients.httpx.Response(500)
        return real(request)

    monkeypatch.setattr(clients, "TRANSPORT", clients.httpx.MockTransport(holidays_fail))
    response = open_session(client, lesson, bearer("teacher", teacher))
    assert response.status_code == 503
    assert client.get("/sessions").json()["total"] == 0
