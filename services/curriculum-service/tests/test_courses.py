"""Part 4 of step 25: courses, the teacher check in people-service and the classes check in
schedule-service (decisions 031, 032)."""

import uuid

import pytest
from conftest import make_token

BCS = {"code": "BCS", "name": "Computer Science", "degree": "bachelor", "semesters": 6,
       "ects_total": 180}  # fmt: skip
WINTER = {"name": "Winter 2026/27", "start_date": "2026-10-01", "end_date": "2027-01-31"}


def create(client, collection: str, body: dict) -> dict:
    response = client.post(f"/{collection}", json=body)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def plan(client) -> dict:
    """One programme, two subjects and one semester to build courses on."""
    programme = create(client, "programmes", BCS)["id"]
    subjects = [
        create(client, "subjects", {"code": code, "name": code, "ects": 5,
                                    "programme_id": programme, "semester_number": 1})["id"]
        for code in ("BCS-1-01", "BCS-1-02")
    ]  # fmt: skip
    return {"subjects": subjects, "semester": create(client, "semesters", WINTER)["id"]}


def course_body(plan: dict, teacher: str, index: int = 0) -> dict:
    return {"subject_id": plan["subjects"][index], "semester_id": plan["semester"],
            "teacher_id": teacher}  # fmt: skip


def test_create_read_and_filter_courses(client, others, plan):
    dinu, popa = others.teacher(), others.teacher()
    first = client.post("/courses", json=course_body(plan, dinu))
    assert first.status_code == 201
    course = first.json()
    assert first.headers["location"] == f"/courses/{course['id']}"
    assert client.get(f"/courses/{course['id']}").json() == course
    create(client, "courses", course_body(plan, popa, 1))

    by_teacher = client.get("/courses", params={"teacher_id": dinu}).json()
    assert [item["id"] for item in by_teacher["items"]] == [course["id"]]
    by_semester = client.get("/courses", params={"semester_id": plan["semester"]}).json()
    assert by_semester["total"] == 2


def test_caller_token_is_forwarded_to_people_service(client, others, plan):
    create(client, "courses", course_body(plan, others.teacher()))
    assert others.tokens == [client.headers["Authorization"]]


def test_second_course_of_a_subject_in_a_semester_is_409(client, others, plan):
    create(client, "courses", course_body(plan, others.teacher()))
    response = client.post("/courses", json=course_body(plan, others.teacher()))
    assert (response.status_code, response.json()["type"]) == (409, "course_exists")


@pytest.mark.parametrize(
    ("change", "kind"),
    [
        ({"teacher_id": str(uuid.uuid4())}, "unknown_teacher"),
        ({"subject_id": str(uuid.uuid4())}, "unknown_subject"),
        ({"semester_id": str(uuid.uuid4())}, "unknown_semester"),
    ],
)
def test_unknown_teacher_subject_or_semester_is_422(client, others, plan, change, kind):
    response = client.post("/courses", json={**course_body(plan, others.teacher()), **change})
    assert (response.status_code, response.json()["type"]) == (422, kind)


@pytest.mark.parametrize("failure", ["down", "500"])
def test_people_service_trouble_is_503_and_nothing_is_stored(client, others, plan, failure):
    if failure == "down":
        others.down.add("people-service")
    else:
        others.status["people-service"] = 500
    response = client.post("/courses", json=course_body(plan, str(uuid.uuid4())))
    assert (response.status_code, response.json()["type"]) == (503, "service_unavailable")
    assert client.get("/courses").json()["total"] == 0


def test_teacher_changes_while_the_course_has_no_classes(client, others, plan):
    course = create(client, "courses", course_body(plan, others.teacher()))
    popa = others.teacher()
    response = client.patch(f"/courses/{course['id']}", json={"teacher_id": popa})
    assert response.status_code == 200
    assert response.json()["teacher_id"] == popa
    assert response.json()["updated_at"] >= course["updated_at"]


def test_teacher_change_is_409_while_the_course_has_classes(client, others, plan):
    dinu = others.teacher()
    course = create(client, "courses", course_body(plan, dinu))
    others.classes[course["id"]] = 2
    response = client.patch(f"/courses/{course['id']}", json={"teacher_id": others.teacher()})
    assert (response.status_code, response.json()["type"]) == (409, "course_has_classes")
    assert client.get(f"/courses/{course['id']}").json()["teacher_id"] == dinu


def test_classes_without_course_id_from_an_old_schedule_service_do_not_block(client, others, plan):
    """Before step 26 schedule-service ignores ?course_id= and its classes have no course_id."""
    course = create(client, "courses", course_body(plan, others.teacher()))
    others.ignores_course_filter = True
    response = client.patch(f"/courses/{course['id']}", json={"teacher_id": others.teacher()})
    assert response.status_code == 200


def test_teacher_change_is_503_when_schedule_service_is_down(client, others, plan):
    dinu = others.teacher()
    course = create(client, "courses", course_body(plan, dinu))
    others.down.add("schedule-service")
    response = client.patch(f"/courses/{course['id']}", json={"teacher_id": others.teacher()})
    assert (response.status_code, response.json()["type"]) == (503, "service_unavailable")
    assert client.get(f"/courses/{course['id']}").json()["teacher_id"] == dinu


def test_unknown_course_is_404_on_patch(client, others):
    response = client.patch(f"/courses/{uuid.uuid4()}", json={"teacher_id": others.teacher()})
    assert (response.status_code, response.json()["type"]) == (404, "not_found")


@pytest.mark.parametrize("role", ["student", "teacher"])
def test_only_admins_create_or_change_courses(client, others, plan, role):
    course = create(client, "courses", course_body(plan, others.teacher()))
    client.headers["Authorization"] = f"Bearer {make_token(role)}"
    created = client.post("/courses", json=course_body(plan, others.teacher(), 1))
    changed = client.patch(f"/courses/{course['id']}", json={"teacher_id": others.teacher()})
    assert (created.status_code, changed.status_code) == (403, 403)
    assert client.get(f"/courses/{course['id']}").status_code == 200
    assert len(others.tokens) == 1  # refused before any call to another service
