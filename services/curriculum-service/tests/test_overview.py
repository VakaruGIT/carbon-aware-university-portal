"""Step 29: GET /students/{id}/overview, one read for the student pages (decision 035)."""

import uuid
from datetime import date

import pytest
from conftest import make_token

from app.routes import students

BCS = {"code": "BCS", "name": "Computer Science", "degree": "bachelor", "semesters": 6,
       "ects_total": 180}  # fmt: skip
SEMESTERS = {
    "past": ("Summer 2026", "2026-03-01", "2026-07-31"),
    "winter": ("Winter 2026/27", "2026-10-01", "2027-01-31"),
    "next": ("Summer 2027", "2027-03-01", "2027-07-31"),
}


def create(client, collection: str, body: dict) -> dict:
    response = client.post(f"/{collection}", json=body)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def school(client, others) -> dict:
    """BCS with two semester-1 subjects; each semester has a course of the first subject, Winter
    also of the second. The student is in BCS, semester number 1, enrolled in the Winter courses
    and the Summer 2026 one; another student only in one Winter course."""
    programme = create(client, "programmes", BCS)
    subjects = [
        create(client, "subjects", {"code": code, "name": name, "ects": 5,
                                    "programme_id": programme["id"], "semester_number": 1})
        for code, name in (("BCS-1-02", "Databases"), ("BCS-1-01", "Programming 1"))
    ]  # fmt: skip
    semesters = {
        key: create(client, "semesters", {"name": n, "start_date": s, "end_date": e})
        for key, (n, s, e) in SEMESTERS.items()
    }

    def course(subject: dict, semester: str) -> dict:
        body = {"subject_id": subject["id"], "semester_id": semesters[semester]["id"],
                "teacher_id": others.teacher()}  # fmt: skip
        return create(client, "courses", body)

    winter = [course(subjects[0], "winter"), course(subjects[1], "winter")]
    past = course(subjects[0], "past")
    course(subjects[0], "next")

    student, other = others.student(), others.student()
    for person in (student, other):
        body = {"student_id": person, "programme_id": programme["id"], "semester_number": 1}
        create(client, "programme-enrolments", body)
    for c in (*winter, past):
        create(client, "course-enrolments", {"student_id": student, "course_id": c["id"]})
    create(client, "course-enrolments", {"student_id": other, "course_id": winter[0]["id"]})
    return {"student": student, "programme": programme, "semesters": semesters, "winter": winter}


def at(monkeypatch, day: str) -> None:
    monkeypatch.setattr(students, "today", lambda: date.fromisoformat(day))


def test_overview_has_programme_semester_and_own_courses(client, school, monkeypatch):
    at(monkeypatch, "2026-11-04")
    response = client.get(f"/students/{school['student']}/overview")
    assert response.status_code == 200
    body = response.json()
    assert (body["student_id"], body["semester_number"]) == (school["student"], 1)
    assert body["programme"]["code"] == "BCS" and body["programme"]["ects_total"] == 180
    assert body["semester"]["name"] == "Winter 2026/27"
    assert [c["subject"]["code"] for c in body["courses"]] == ["BCS-1-01", "BCS-1-02"]
    assert {c["id"] for c in body["courses"]} == {c["id"] for c in school["winter"]}
    first = body["courses"][0]
    expected = {"code": "BCS-1-01", "name": "Programming 1", "ects": 5, "semester_number": 1}
    assert first["subject"] == {"id": first["subject"]["id"], **expected}
    assert uuid.UUID(first["teacher_id"])


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2026-10-01", "Winter 2026/27"),  # first day counts
        ("2027-01-31", "Winter 2026/27"),  # last day counts
        ("2026-08-15", "Winter 2026/27"),  # between semesters: the next one
        ("2027-09-01", "Summer 2027"),  # after all: the latest
        ("2025-01-01", "Summer 2026"),  # before all: the next (first) one
    ],
)
def test_current_semester_rule(client, school, monkeypatch, day, expected):
    at(monkeypatch, day)
    body = client.get(f"/students/{school['student']}/overview").json()
    assert body["semester"]["name"] == expected


def test_semester_can_be_chosen_and_an_unknown_one_is_422(client, school):
    past = school["semesters"]["past"]["id"]
    body = client.get(f"/students/{school['student']}/overview?semester_id={past}").json()
    assert body["semester"]["name"] == "Summer 2026"
    assert len(body["courses"]) == 1
    response = client.get(f"/students/{school['student']}/overview?semester_id={uuid.uuid4()}")
    assert (response.status_code, response.json()["type"]) == (422, "unknown_semester")


def test_a_semester_without_own_courses_gives_an_empty_list(client, school):
    upcoming = school["semesters"]["next"]["id"]
    body = client.get(f"/students/{school['student']}/overview?semester_id={upcoming}").json()
    assert body["courses"] == []


def test_without_programme_enrolment_it_is_404(client, others):
    response = client.get(f"/students/{others.student()}/overview")
    assert (response.status_code, response.json()["type"]) == (404, "not_found")


def test_without_any_semester_semester_is_null(client, others):
    programme = create(client, "programmes", BCS)
    student = others.student()
    body = {"student_id": student, "programme_id": programme["id"], "semester_number": 1}
    create(client, "programme-enrolments", body)
    body = client.get(f"/students/{student}/overview").json()
    assert (body["semester"], body["courses"]) == (None, [])


def test_the_student_may_read_it_but_not_without_a_token(client, raw_client, school):
    path = f"/students/{school['student']}/overview"
    own = make_token("student", person_id=school["student"])  # others: test_own_data.py (036)
    client.headers["Authorization"] = f"Bearer {own}"
    assert client.get(path).status_code == 200
    del raw_client.headers["Authorization"]
    assert raw_client.get(path).status_code == 401
