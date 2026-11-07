"""Part 5 of step 25: programme enrolments and the strict course enrolment rule (decision 031)."""

import uuid

import pytest
from conftest import make_token

WINTER = {"name": "Winter 2026/27", "start_date": "2026-10-01", "end_date": "2027-01-31"}


def create(client, collection: str, body: dict) -> dict:
    response = client.post(f"/{collection}", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def programme(client, code: str, semesters: int = 6) -> str:
    body = {"code": code, "name": code, "degree": "bachelor", "semesters": semesters,
            "ects_total": 180}  # fmt: skip
    return create(client, "programmes", body)["id"]


def course(client, others, semester: str, programme_id: str, code: str, number: int) -> str:
    subject = create(client, "subjects", {"code": code, "name": code, "ects": 5,
                                          "programme_id": programme_id,
                                          "semester_number": number})["id"]  # fmt: skip
    body = {"subject_id": subject, "semester_id": semester, "teacher_id": others.teacher()}
    return create(client, "courses", body)["id"]


@pytest.fixture
def school(client, others) -> dict:
    """BCS and BDS; BCS has a course in semester number 1 and one in 2, BDS one in 1."""
    semester = create(client, "semesters", WINTER)["id"]
    bcs, bds = programme(client, "BCS"), programme(client, "BDS")
    return {
        "bcs": bcs,
        "bds": bds,
        "bcs_1": course(client, others, semester, bcs, "BCS-1-01", 1),
        "bcs_2": course(client, others, semester, bcs, "BCS-2-01", 2),
        "bds_1": course(client, others, semester, bds, "BDS-1-01", 1),
    }


def put_in_programme(client, others, programme_id: str, number: int = 1) -> str:
    student = others.student()
    body = {"student_id": student, "programme_id": programme_id, "semester_number": number}
    create(client, "programme-enrolments", body)
    return student


def enrol(client, student: str, course_id: str):
    return client.post("/course-enrolments", json={"student_id": student, "course_id": course_id})


# Programme enrolments


def test_programme_enrolment_is_created_read_and_listed(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    read = client.get(f"/programme-enrolments/{student}").json()
    assert (read["programme_id"], read["semester_number"]) == (school["bcs"], 1)
    put_in_programme(client, others, school["bds"])
    listed = client.get("/programme-enrolments", params={"programme_id": school["bcs"]}).json()
    assert [item["student_id"] for item in listed["items"]] == [student]


def test_a_student_has_one_programme_enrolment(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    body = {"student_id": student, "programme_id": school["bds"], "semester_number": 1}
    response = client.post("/programme-enrolments", json=body)
    assert (response.status_code, response.json()["type"]) == (409, "already_in_programme")


@pytest.mark.parametrize(
    ("change", "kind"),
    [
        ({"student_id": str(uuid.uuid4())}, "unknown_student"),
        ({"programme_id": str(uuid.uuid4())}, "unknown_programme"),
        ({"semester_number": 7}, "validation_error"),  # BCS has 6
    ],
)
def test_programme_enrolment_needs_known_student_programme_and_number(
    client, others, school, change, kind
):
    body = {"student_id": others.student(), "programme_id": school["bcs"], "semester_number": 1}
    response = client.post("/programme-enrolments", json={**body, **change})
    assert (response.status_code, response.json()["type"]) == (422, kind)


def test_people_service_down_is_503_for_programme_enrolment(client, others, school):
    others.down.add("people-service")
    body = {"student_id": str(uuid.uuid4()), "programme_id": school["bcs"], "semester_number": 1}
    response = client.post("/programme-enrolments", json=body)
    assert (response.status_code, response.json()["type"]) == (503, "service_unavailable")


def test_semester_number_changes_within_the_programme(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    path = f"/programme-enrolments/{student}"
    assert client.patch(path, json={"semester_number": 2}).json()["semester_number"] == 2
    too_far = client.patch(path, json={"semester_number": 7})
    assert (too_far.status_code, too_far.json()["type"]) == (422, "validation_error")
    null = client.patch(path, json={"semester_number": None})
    assert null.status_code == 422
    missing = client.patch(f"/programme-enrolments/{uuid.uuid4()}", json={"semester_number": 2})
    assert missing.status_code == 404


# The course enrolment rule


def test_student_is_enrolled_in_a_course_of_their_programme_and_semester_number(
    client, others, school
):
    student = put_in_programme(client, others, school["bcs"])
    response = enrol(client, student, school["bcs_1"])
    assert response.status_code == 201
    enrolment = response.json()
    assert response.headers["location"] == f"/course-enrolments/{enrolment['id']}"
    assert client.get(f"/course-enrolments/{enrolment['id']}").json() == enrolment
    by_course = client.get("/course-enrolments", params={"course_id": school["bcs_1"]}).json()
    assert [item["student_id"] for item in by_course["items"]] == [student]


@pytest.mark.parametrize(
    ("in_programme", "course_key", "kind"),
    [
        (False, "bcs_1", "no_programme_enrolment"),
        (True, "bds_1", "not_in_programme"),
        (True, "bcs_2", "wrong_semester_number"),
        (True, None, "unknown_course"),
    ],
)
def test_course_enrolment_rule_refusals(client, others, school, in_programme, course_key, kind):
    student = put_in_programme(client, others, school["bcs"]) if in_programme else others.student()
    course_id = school[course_key] if course_key else str(uuid.uuid4())
    response = enrol(client, student, course_id)
    assert (response.status_code, response.json()["type"]) == (422, kind)
    assert client.get("/course-enrolments").json()["total"] == 0


def test_enrolling_twice_is_409(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    enrol(client, student, school["bcs_1"])
    response = enrol(client, student, school["bcs_1"])
    assert (response.status_code, response.json()["type"]) == (409, "already_enrolled")


def test_next_semester_number_opens_its_courses(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    client.patch(f"/programme-enrolments/{student}", json={"semester_number": 2})
    assert enrol(client, student, school["bcs_2"]).status_code == 201


def test_course_enrolment_asks_no_other_service(client, others, school):
    student = put_in_programme(client, others, school["bcs"])
    others.down.update({"people-service", "schedule-service"})
    assert enrol(client, student, school["bcs_1"]).status_code == 201


@pytest.mark.parametrize("role", ["student", "teacher"])
def test_only_admins_enrol(client, others, school, role):
    student = put_in_programme(client, others, school["bcs"])
    own = student if role == "student" else None  # a student reads only their own (036)
    client.headers["Authorization"] = f"Bearer {make_token(role, person_id=own)}"
    refused = [
        enrol(client, student, school["bcs_1"]),
        client.post("/programme-enrolments", json={"student_id": others.student(),
                                                   "programme_id": school["bcs"],
                                                   "semester_number": 1}),
        client.patch(f"/programme-enrolments/{student}", json={"semester_number": 2}),
    ]  # fmt: skip
    assert [response.status_code for response in refused] == [403, 403, 403]
    assert client.get(f"/programme-enrolments/{student}").status_code == 200
    assert client.get("/course-enrolments").status_code == 200
