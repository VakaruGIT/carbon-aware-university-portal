"""Decision 036: a student reads only their own programme enrolment, course enrolments and
overview; teacher and admin read any; the catalogue stays readable for every login."""

import uuid

import pytest
from conftest import make_token

BCS = {"code": "BCS", "name": "Computer Science", "degree": "bachelor", "semesters": 6,
       "ects_total": 180}  # fmt: skip


def create(client, collection: str, body: dict) -> dict:
    response = client.post(f"/{collection}", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def bearer(role: str, person_id: str | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=person_id)}"}


@pytest.fixture
def school(client, others) -> dict:
    """BCS, one semester-1 course; Ana and Bob are both in BCS and in the course."""
    programme = create(client, "programmes", BCS)
    subject = create(
        client,
        "subjects",
        {
            "code": "BCS-1-01",
            "name": "Programming 1",
            "ects": 5,
            "programme_id": programme["id"],
            "semester_number": 1,
        },
    )
    semester = create(
        client,
        "semesters",
        {"name": "Winter 2026/27", "start_date": "2026-10-01", "end_date": "2027-01-31"},
    )
    course = create(client, "courses", {"subject_id": subject["id"], "semester_id": semester["id"],
                                        "teacher_id": others.teacher()})  # fmt: skip
    ids = {"ana": others.student(), "bob": others.student()}
    enrolments = {}
    for name, student in ids.items():
        create(
            client,
            "programme-enrolments",
            {"student_id": student, "programme_id": programme["id"], "semester_number": 1},
        )
        enrolments[name] = create(
            client, "course-enrolments", {"student_id": student, "course_id": course["id"]}
        )["id"]
    return {**ids, "enrolments": enrolments, "course": course["id"]}  # fmt: skip


def own_paths(school: dict, name: str) -> list[str]:
    student = school[name]
    return [
        f"/programme-enrolments/{student}",
        f"/course-enrolments/{school['enrolments'][name]}",
        f"/students/{student}/overview",
    ]


def test_student_reads_own_data(client, school):
    headers = bearer("student", school["ana"])
    for path in own_paths(school, "ana"):
        assert client.get(path, headers=headers).status_code == 200, path


def test_another_students_data_is_403(client, school):
    headers = bearer("student", school["ana"])
    for path in own_paths(school, "bob"):
        response = client.get(path, headers=headers)
        assert response.status_code == 403, path
        assert response.json()["type"] == "forbidden"


@pytest.mark.parametrize("path", ["/programme-enrolments/{}", "/students/{}/overview"])
def test_unknown_student_id_in_the_path_is_403_not_404(client, school, path):
    response = client.get(path.format(uuid.uuid4()), headers=bearer("student", school["ana"]))
    assert response.status_code == 403


def test_unknown_course_enrolment_is_404(client, school):
    response = client.get(f"/course-enrolments/{uuid.uuid4()}", headers=bearer("student"))
    assert response.status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/programme-enrolments",
        "/course-enrolments",
        "/course-enrolments?student_id={bob}",
        "/course-enrolments?course_id={course}",
    ],
)
def test_student_lists_hold_only_own_rows(client, school, path):
    body = client.get(path.format(**school), headers=bearer("student", school["ana"])).json()
    expected = [] if "{bob}" in path else [school["ana"]]
    assert [row["student_id"] for row in body["items"]] == expected
    assert body["total"] == len(expected)


def test_student_without_person_id_sees_nothing(client, school):
    headers = bearer("student")
    assert all(client.get(p, headers=headers).status_code == 403 for p in own_paths(school, "ana"))
    for path in ("/programme-enrolments", "/course-enrolments"):
        assert client.get(path, headers=headers).json()["total"] == 0


@pytest.mark.parametrize("role", ["teacher", "admin"])
def test_teacher_and_admin_read_every_student(client, school, role):
    headers = bearer(role)
    assert all(client.get(p, headers=headers).status_code == 200 for p in own_paths(school, "bob"))
    for path in ("/programme-enrolments", "/course-enrolments"):
        assert client.get(path, headers=headers).json()["total"] == 2


def test_catalogue_stays_readable_for_a_student(client, school):
    headers = bearer("student", school["ana"])
    for path in (
        "/programmes",
        "/subjects",
        "/semesters",
        "/courses",
        f"/courses/{school['course']}",
    ):
        assert client.get(path, headers=headers).status_code == 200, path
