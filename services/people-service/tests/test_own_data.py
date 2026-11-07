"""Decision 036: a student reads only their own student record; teacher and admin read any."""

import uuid

import pytest
from conftest import make_token

ANA = {"name": "Ana Own", "email": "ana.own@example.com", "group": "A1"}
BOB = {"name": "Bob Other", "email": "bob.other@example.com", "group": "A1"}
TEACHER = {"name": "Dr. Open", "email": "dr.open@example.com", "department": "CS"}


def bearer(role: str, person_id: str | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=person_id)}"}


@pytest.fixture
def people(client) -> dict:
    """Two students and a teacher, created by the admin `client`."""
    return {
        name: client.post(path, json=body).json()["id"]
        for name, path, body in [
            ("ana", "/students", ANA),
            ("bob", "/students", BOB),
            ("teacher", "/teachers", TEACHER),
        ]
    }


def test_student_reads_own_record(client, people):
    response = client.get(f"/students/{people['ana']}", headers=bearer("student", people["ana"]))
    assert response.status_code == 200
    assert response.json()["email"] == ANA["email"]


@pytest.mark.parametrize("target", ["bob", "unknown"])
def test_other_or_unknown_student_is_403(client, people, target):
    student_id = people.get(target, str(uuid.uuid4()))
    response = client.get(f"/students/{student_id}", headers=bearer("student", people["ana"]))
    assert response.status_code == 403
    assert response.json()["type"] == "forbidden"


@pytest.mark.parametrize("query", ["", "?group=A1"])
def test_student_list_has_only_own_row(client, people, query):
    body = client.get(f"/students{query}", headers=bearer("student", people["ana"])).json()
    assert [row["id"] for row in body["items"]] == [people["ana"]]
    assert body["total"] == 1


def test_student_without_person_id_sees_nothing(client, people):
    headers = bearer("student")
    assert client.get(f"/students/{people['ana']}", headers=headers).status_code == 403
    body = client.get("/students", headers=headers).json()
    assert body["items"] == [] and body["total"] == 0


@pytest.mark.parametrize("role", ["teacher", "admin"])
def test_teacher_and_admin_read_every_student(client, people, role):
    headers = bearer(role, people["teacher"] if role == "teacher" else None)
    assert client.get("/students", headers=headers).json()["total"] == 2
    assert client.get(f"/students/{people['bob']}", headers=headers).status_code == 200


def test_teachers_stay_readable_for_a_student(client, people):
    headers = bearer("student", people["ana"])
    assert client.get(f"/teachers/{people['teacher']}", headers=headers).status_code == 200
    assert client.get("/teachers", headers=headers).json()["total"] == 1


def test_several_students_by_id_and_a_student_still_sees_only_itself(client, people):
    """Decision 041: ?id= like /teachers (at most 50); decision 036 still narrows a student."""
    query = f"/students?id={people['ana']}&id={people['bob']}"
    body = client.get(query, headers=bearer("teacher", people["teacher"])).json()
    assert sorted(row["id"] for row in body["items"]) == sorted([people["ana"], people["bob"]])
    own = client.get(query, headers=bearer("student", people["ana"])).json()
    assert [row["id"] for row in own["items"]] == [people["ana"]]
    too_many = "&".join(f"id={uuid.uuid4()}" for _ in range(51))
    assert client.get(f"/students?{too_many}").status_code == 422
