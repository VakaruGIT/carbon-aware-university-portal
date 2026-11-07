"""Check-in rules of decision 038, in order; own-data list of decision 036; metrics."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import make_token
from prometheus_client import REGISTRY


def bearer(role: str, person_id: str | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=person_id)}"}


def counted(result: str) -> float:
    value = REGISTRY.get_sample_value("attendance_check_ins_total", {"result": result})
    return value or 0.0


@pytest.fixture
def setup(client, clock, others) -> dict:
    """An open session with Ana and Bob on the roster; the current code."""
    ana, bob = str(uuid.uuid4()), str(uuid.uuid4())
    lesson = others.add_class(str(uuid.uuid4()), [ana, bob])
    session = client.post("/sessions", json={"class_id": lesson["id"]}).json()
    code = client.get(f"/sessions/{session['id']}/code").json()["code"]
    calls_before = len(others.calls)
    return {"ana": ana, "bob": bob, "session": session, "code": code, "calls": calls_before}


def check_in(client, code: str, headers: dict):
    return client.post("/check-ins", json={"code": code}, headers=headers)


def test_student_on_the_roster_checks_in(client, others, setup):
    before = counted("ok")
    response = check_in(client, setup["code"], bearer("student", setup["ana"]))
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["session_id"], body["student_id"]) == (setup["session"]["id"], setup["ana"])
    assert response.headers["location"] == f"/check-ins/{body['id']}"
    assert counted("ok") == before + 1
    assert len(others.calls) == setup["calls"]  # no other service asked on check-in
    session = client.get(f"/sessions/{setup['session']['id']}").json()
    assert session["check_in_count"] == 1
    listed = client.get(f"/sessions/{setup['session']['id']}/check-ins").json()
    assert [row["student_id"] for row in listed["items"]] == [setup["ana"]]


@pytest.mark.parametrize(
    "role, person",
    [("teacher", "ana"), ("admin", None), ("student", None)],
    ids=["teacher", "admin", "student without person_id"],
)
def test_only_a_linked_student_checks_in(client, setup, role, person):
    before = counted("forbidden")
    response = check_in(client, setup["code"], bearer(role, setup.get(person)))
    assert (response.status_code, response.json()["type"]) == (403, "forbidden")
    assert counted("forbidden") == before + 1


def test_bad_code_is_422_before_anything_else(client, clock, setup):
    """A bad code wins over a closed session and a missing roster entry."""
    client.post(f"/sessions/{setup['session']['id']}/close")
    stranger = bearer("student", str(uuid.uuid4()))
    for code in ["junk", setup["code"][:-2] + "AA"]:
        response = check_in(client, code, stranger)
        assert (response.status_code, response.json()["type"]) == (422, "invalid_code")


def test_non_ascii_code_is_422_not_500(client, setup):
    response = check_in(client, setup["code"][:-1] + "é", bearer("student", setup["ana"]))
    assert (response.status_code, response.json()["type"]) == (422, "invalid_code")


def test_expired_code_is_422(client, clock, setup):
    clock.advance(20)
    response = check_in(client, setup["code"], bearer("student", setup["ana"]))
    assert (response.status_code, response.json()["type"]) == (422, "invalid_code")


def test_closed_session_is_409(client, clock, setup):
    client.post(f"/sessions/{setup['session']['id']}/close")
    response = check_in(client, setup["code"], bearer("student", setup["ana"]))
    assert (response.status_code, response.json()["type"]) == (409, "session_closed")


def test_student_not_on_the_roster_is_403(client, setup):
    before = counted("not_on_roster")
    response = check_in(client, setup["code"], bearer("student", str(uuid.uuid4())))
    assert (response.status_code, response.json()["type"]) == (403, "not_on_roster")
    assert counted("not_on_roster") == before + 1
    assert client.get("/check-ins").json()["total"] == 0


def test_second_check_in_is_409(client, setup):
    headers = bearer("student", setup["ana"])
    assert check_in(client, setup["code"], headers).status_code == 201
    again = check_in(client, setup["code"], headers)
    assert (again.status_code, again.json()["type"]) == (409, "already_checked_in")
    assert client.get("/check-ins").json()["total"] == 1


def test_two_check_ins_at_once_store_one(client, setup):
    headers = bearer("student", setup["ana"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: check_in(client, setup["code"], headers), range(2)))
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert client.get("/check-ins").json()["total"] == 1


def test_student_lists_only_own_check_ins(client, setup):
    for name in ("ana", "bob"):
        check_in(client, setup["code"], bearer("student", setup[name]))
    ana = bearer("student", setup["ana"])
    for query in ("", f"?student_id={setup['bob']}", f"?session_id={setup['session']['id']}"):
        body = client.get(f"/check-ins{query}", headers=ana).json()
        expected = [] if "student_id" in query else [setup["ana"]]
        assert [row["student_id"] for row in body["items"]] == expected, query
    assert client.get("/check-ins").json()["total"] == 2  # admin; teachers: own sessions (041)
    assert client.get("/check-ins", headers=bearer("student")).json()["total"] == 0


def test_check_in_needs_a_token(raw_client):
    assert raw_client.post("/check-ins", json={"code": "x"}).status_code == 401


def test_teacher_lists_only_check_ins_of_own_sessions(client, clock, others, setup):
    """Decision 041: narrowed by the session's teacher, whatever the filters say."""
    check_in(client, setup["code"], bearer("student", setup["ana"]))
    own = others.classes[setup["session"]["class_id"]]["teacher_id"]
    # Ana also checks in to a session of another teacher.
    other_lesson = others.add_class(str(uuid.uuid4()), [setup["ana"]])
    other = client.post("/sessions", json={"class_id": other_lesson["id"]}).json()
    other_code = client.get(f"/sessions/{other['id']}/code").json()["code"]
    check_in(client, other_code, bearer("student", setup["ana"]))

    mine = client.get(f"/check-ins?student_id={setup['ana']}", headers=bearer("teacher", own))
    assert [row["session_id"] for row in mine.json()["items"]] == [setup["session"]["id"]]
    theirs = client.get(f"/check-ins?session_id={other['id']}", headers=bearer("teacher", own))
    assert theirs.json()["total"] == 0
    assert client.get("/check-ins", headers=bearer("teacher")).json()["total"] == 0  # no person_id
    assert client.get("/check-ins").json()["total"] == 2  # admin
