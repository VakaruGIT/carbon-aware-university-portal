"""Step 26: classes belong to a course; teacher and semester come from curriculum-service; no room
or teacher overlap within a semester (decision 032)."""

import threading
import uuid

import httpx
import pytest
from conftest import make_token
from test_api import assert_problem, parse_utc, room

from app import curriculum_client

SEMESTER, OTHER_SEMESTER = str(uuid.uuid4()), str(uuid.uuid4())


class FakeCurriculum:
    """Stands in for curriculum-service: knows the courses in `courses`, or fails on demand."""

    def __init__(self) -> None:
        self.courses: dict[str, dict] = {}
        self.status: int | None = None  # force this answer for every call
        self.error: Exception | None = None  # raise this instead of answering
        self.body: object | None = None  # answer 200 with this body
        self.calls: list[str] = []
        self.tokens: list[str | None] = []

    def course(self, semester: str = SEMESTER, teacher: str | None = None) -> str:
        course_id = str(uuid.uuid4())
        self.courses[course_id] = {
            "id": course_id,
            "subject_id": str(uuid.uuid4()),
            "semester_id": semester,
            "teacher_id": teacher or str(uuid.uuid4()),
        }
        return course_id

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request.url.path)
        self.tokens.append(request.headers.get("authorization"))
        if self.error:
            raise self.error
        if self.status:
            return httpx.Response(self.status)
        if self.body is not None:
            return httpx.Response(200, json=self.body)
        course = self.courses.get(request.url.path.rsplit("/", 1)[1])
        return httpx.Response(200, json=course) if course else httpx.Response(404)


@pytest.fixture
def curriculum(monkeypatch) -> FakeCurriculum:
    fake = FakeCurriculum()
    monkeypatch.setattr(curriculum_client, "TRANSPORT", httpx.MockTransport(fake))
    return fake


def class_body(course_id: str, room_id: str, **fields) -> dict:
    return {
        "course_id": course_id,
        "room_id": room_id,
        "weekday": "monday",
        "start_time": "08:00",
        "end_time": "11:00",
    } | fields


def make_class(client, course_id: str, room_id: str, **fields) -> dict:
    response = client.post("/classes", json=class_body(course_id, room_id, **fields))
    assert response.status_code == 201, response.text
    return response.json()


# --- the course decides teacher and semester ---


def test_class_copies_teacher_and_semester_from_its_course(client, curriculum):
    teacher = str(uuid.uuid4())
    course = curriculum.course(teacher=teacher)
    r = room(client)
    response = client.post("/classes", json=class_body(course, r["id"]))
    assert response.status_code == 201
    created = response.json()
    assert response.headers["location"] == f"/classes/{created['id']}"
    assert (created["course_id"], created["semester_id"], created["teacher_id"]) == (
        course,
        SEMESTER,
        teacher,
    )
    assert (created["weekday"], created["start_time"], created["end_time"]) == (
        "monday",
        "08:00",
        "11:00",
    )
    assert "name" not in created
    assert client.get(f"/classes/{created['id']}").json() == created
    assert curriculum.calls == [f"/courses/{course}"]


@pytest.mark.parametrize("old_field", [{"teacher_id": str(uuid.uuid4())}, {"name": "Databases"}])
def test_teacher_id_and_name_are_not_accepted(client, curriculum, old_field):
    """An old client learns about the change (422) instead of having its teacher ignored."""
    body = class_body(curriculum.course(), room(client)["id"], **old_field)
    error = assert_problem(client.post("/classes", json=body), 422, "validation_error")
    assert error["errors"][0]["field"] == next(iter(old_field))
    assert curriculum.calls == []


def test_unknown_course_is_422_and_nothing_is_saved(client, curriculum):
    body = class_body(str(uuid.uuid4()), room(client)["id"])
    assert_problem(client.post("/classes", json=body), 422, "unknown_course")
    assert client.get("/classes").json()["total"] == 0


@pytest.mark.parametrize(
    "failure",
    [
        {"error": httpx.ConnectError("down")},
        {"error": httpx.ReadTimeout("slow")},
        {"status": 503},
        {"status": 500},
        {"body": {"id": "not-a-uuid"}},
    ],
)
def test_curriculum_trouble_is_503_and_nothing_is_saved(client, curriculum, failure):
    body = class_body(curriculum.course(), room(client)["id"])
    for name, value in failure.items():
        setattr(curriculum, name, value)
    error = assert_problem(client.post("/classes", json=body), 503, "service_unavailable")
    assert "down" not in error["detail"] and "slow" not in error["detail"]
    assert client.get("/classes").json()["total"] == 0


def test_unknown_room_is_422(client, curriculum):
    body = class_body(curriculum.course(), str(uuid.uuid4()))
    assert_problem(client.post("/classes", json=body), 422, "unknown_room")


def test_times_and_weekday_are_checked(client, curriculum):
    course, r = curriculum.course(), room(client)
    for fields in (
        {"start_time": "11:00", "end_time": "10:00"},
        {"start_time": "10:00", "end_time": "10:00"},
        {"weekday": "Monday"},
        {"start_time": "10:00:30"},
        {"end_time": "11:00Z"},
    ):
        response = client.post("/classes", json=class_body(course, r["id"], **fields))
        assert_problem(response, 422, "validation_error")
    assert client.get("/classes").json()["total"] == 0


# --- no overlaps within a semester ---


def test_same_room_at_an_overlapping_time_is_room_busy(client, curriculum):
    r = room(client)
    make_class(client, curriculum.course(), r["id"], start_time="08:00", end_time="11:00")
    body = class_body(curriculum.course(), r["id"], start_time="10:00", end_time="13:00")
    assert_problem(client.post("/classes", json=body), 409, "room_busy")
    assert client.get("/classes").json()["total"] == 1


def test_same_teacher_at_an_overlapping_time_is_teacher_busy(client, curriculum):
    teacher = str(uuid.uuid4())
    make_class(client, curriculum.course(teacher=teacher), room(client)["id"])
    body = class_body(curriculum.course(teacher=teacher), room(client)["id"])
    assert_problem(client.post("/classes", json=body), 409, "teacher_busy")


def test_room_busy_is_reported_before_teacher_busy(client, curriculum):
    teacher, r = str(uuid.uuid4()), room(client)
    make_class(client, curriculum.course(teacher=teacher), r["id"])
    body = class_body(curriculum.course(teacher=teacher), r["id"])
    assert_problem(client.post("/classes", json=body), 409, "room_busy")


@pytest.mark.parametrize(
    "second",
    [
        {"start_time": "11:00", "end_time": "14:00"},  # touching times do not overlap
        {"weekday": "tuesday"},
        {"semester": OTHER_SEMESTER},
    ],
)
def test_no_clash_when_times_touch_or_day_or_semester_differ(client, curriculum, second):
    teacher, r = str(uuid.uuid4()), room(client)
    make_class(client, curriculum.course(teacher=teacher), r["id"])
    semester = second.pop("semester", SEMESTER)
    course = curriculum.course(semester=semester, teacher=teacher)
    make_class(client, course, r["id"], **second)


def test_patch_into_a_busy_slot_is_refused_and_changes_nothing(client, curriculum):
    r = room(client)
    make_class(client, curriculum.course(), r["id"], weekday="monday")
    moving = make_class(client, curriculum.course(), r["id"], weekday="tuesday")
    response = client.patch(f"/classes/{moving['id']}", json={"weekday": "monday"})
    assert_problem(response, 409, "room_busy")
    assert client.get(f"/classes/{moving['id']}").json()["weekday"] == "tuesday"


def test_patch_of_a_class_does_not_clash_with_itself(client, curriculum):
    created = make_class(client, curriculum.course(), room(client)["id"])
    curriculum.calls.clear()
    response = client.patch(f"/classes/{created['id']}", json={"end_time": "10:00"})
    assert response.status_code == 200
    changed = response.json()
    assert changed["end_time"] == "10:00" and changed["teacher_id"] == created["teacher_id"]
    assert parse_utc(changed["updated_at"]) > parse_utc(created["updated_at"])
    assert curriculum.calls == []  # PATCH asks no other service


def test_patch_checks_times_room_and_cannot_change_the_course(client, curriculum):
    created = make_class(client, curriculum.course(), room(client)["id"])
    path = f"/classes/{created['id']}"
    error = assert_problem(
        client.patch(path, json={"start_time": "12:00"}), 422, "validation_error"
    )
    assert error["errors"][0]["field"] == "end_time"
    assert_problem(client.patch(path, json={"room_id": str(uuid.uuid4())}), 422, "unknown_room")
    assert_problem(client.patch(path, json={"weekday": None}), 422, "validation_error")
    error = assert_problem(
        client.patch(path, json={"course_id": curriculum.course()}), 422, "validation_error"
    )
    assert error["errors"][0]["field"] == "course_id"


def test_a_second_write_waits_for_the_first_and_then_sees_its_class(client):
    """The semester lock: write A has checked and saved but not committed; write B for the same
    room must wait, then find A's class (409). Without the lock B would not see A's uncommitted
    row and both would be saved."""
    from datetime import time

    from sqlalchemy.orm import Session

    from app.classes import check_free
    from app.db import get_engine
    from app.errors import ApiError
    from app.models import Class, Weekday

    room_id = uuid.UUID(room(client)["id"])

    def new_class() -> Class:
        return Class(
            course_id=uuid.uuid4(), semester_id=uuid.UUID(SEMESTER), teacher_id=uuid.uuid4(),
            room_id=room_id, weekday=Weekday.MONDAY, start_time=time(8), end_time=time(11),
        )  # fmt: skip

    outcome: list[str] = []

    def write_b() -> None:
        with Session(get_engine()) as session:
            try:
                check_free(session, new_class())
                outcome.append("saved")
            except ApiError as error:
                outcome.append(error.type)

    with Session(get_engine()) as a:
        first = new_class()
        check_free(a, first)
        a.add(first)
        a.flush()  # written, not committed: only the lock makes B wait for it
        b = threading.Thread(target=write_b)
        b.start()
        b.join(timeout=1)
        assert b.is_alive(), "B did not wait for A's lock"
        a.commit()
    b.join(timeout=10)
    assert outcome == ["room_busy"]


# --- lists, reads, deletes ---


def test_list_filters_by_course_semester_teacher_room_and_weekday(client, curriculum):
    teacher = str(uuid.uuid4())
    first, second = room(client), room(client)
    course = curriculum.course(teacher=teacher)
    make_class(client, course, first["id"], weekday="monday")
    make_class(client, course, first["id"], weekday="thursday")
    make_class(client, curriculum.course(semester=OTHER_SEMESTER), second["id"])

    def total(**params) -> int:
        return client.get("/classes", params=params).json()["total"]

    assert total() == 3
    assert total(course_id=course) == 2
    assert total(semester_id=SEMESTER) == 2
    assert total(teacher_id=teacher) == 2
    assert total(room_id=second["id"]) == 1
    assert total(weekday="thursday") == 1
    page = client.get("/classes", params={"limit": 2, "offset": 2}).json()
    assert (page["total"], len(page["items"])) == (3, 1)
    assert_problem(client.get("/classes", params={"weekday": "funday"}), 422, "validation_error")


def test_reading_and_deleting_classes_do_not_need_curriculum_service(client, curriculum):
    created = make_class(client, curriculum.course(), room(client)["id"])
    curriculum.calls.clear()
    curriculum.error = httpx.ConnectError("down")
    assert client.get("/classes").json()["total"] == 1
    assert client.get(f"/classes/{created['id']}").status_code == 200
    assert client.delete(f"/classes/{created['id']}").status_code == 204
    assert curriculum.calls == []


def test_room_in_use_cannot_be_deleted(client, curriculum):
    r = room(client)
    created = make_class(client, curriculum.course(), r["id"])
    assert_problem(client.delete(f"/rooms/{r['id']}"), 409, "room_in_use")
    client.delete(f"/classes/{created['id']}")
    assert client.delete(f"/rooms/{r['id']}").status_code == 204


# --- the caller's token ---


def test_the_callers_token_goes_to_curriculum_service_and_is_not_logged(client, curriculum, caplog):
    token = make_token("teacher")
    body = class_body(curriculum.course(), room(client)["id"])
    curriculum.status = 500  # a failing lookup logs a warning; it must not contain the token
    with caplog.at_level("DEBUG"):
        response = client.post("/classes", json=body, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503
    assert curriculum.tokens == [f"Bearer {token}"]
    assert token not in caplog.text and token not in response.text


def test_token_refused_by_curriculum_service_is_401_not_503(client, curriculum):
    """The user must log in again; a 503 would make the UI retry for nothing."""
    curriculum.status = 401
    response = client.post("/classes", json=class_body(curriculum.course(), room(client)["id"]))
    assert_problem(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"


def test_classes_of_several_courses_in_one_call(client, curriculum):
    """Decision 035: the student pages ask for the classes of all their courses at once."""
    r = room(client)
    first, second, other = curriculum.course(), curriculum.course(), curriculum.course()
    make_class(client, first, r["id"], weekday="monday")
    make_class(client, second, r["id"], weekday="tuesday")
    make_class(client, other, r["id"], weekday="wednesday")

    page = client.get("/classes", params=[("course_id", first), ("course_id", second)]).json()
    assert page["total"] == 2
    assert {c["course_id"] for c in page["items"]} == {first, second}
    assert client.get("/classes", params={"course_id": first}).json()["total"] == 1


def test_more_than_50_course_ids_are_refused(client):
    params = [("course_id", str(uuid.uuid4())) for _ in range(51)]
    assert_problem(client.get("/classes", params=params), 422, "validation_error")


# --- a teacher writes only the classes of their own courses (decision 050) ---


def teacher_headers(person_id: str | None) -> dict:
    return {"Authorization": f"Bearer {make_token('teacher', person_id=person_id)}"}


def test_teacher_creates_a_class_only_for_a_course_they_teach(raw_client, client, curriculum):
    me = str(uuid.uuid4())
    mine, other = curriculum.course(teacher=me), curriculum.course()
    r = room(client)
    headers = teacher_headers(me)
    response = raw_client.post("/classes", json=class_body(mine, r["id"]), headers=headers)
    assert response.status_code == 201, response.text
    assert response.json()["teacher_id"] == me
    refused = raw_client.post("/classes", json=class_body(other, r["id"]), headers=headers)
    assert_problem(refused, 403, "forbidden")
    assert client.get("/classes").json()["total"] == 1


def test_teacher_without_a_person_id_owns_no_course(raw_client, client, curriculum):
    course = curriculum.course(teacher=str(uuid.uuid4()))
    body = class_body(course, room(client)["id"])
    response = raw_client.post("/classes", json=body, headers=teacher_headers(None))
    assert_problem(response, 403, "forbidden")


def test_teacher_changes_only_own_classes_and_deletes_none(raw_client, client, curriculum):
    me = str(uuid.uuid4())
    r = room(client)
    mine = make_class(client, curriculum.course(teacher=me), r["id"])
    other = make_class(client, curriculum.course(), r["id"], weekday="tuesday")
    headers = teacher_headers(me)
    change = {"start_time": "12:00", "end_time": "14:00"}
    response = raw_client.patch(f"/classes/{mine['id']}", json=change, headers=headers)
    assert response.status_code == 200, response.text
    refused = raw_client.patch(f"/classes/{other['id']}", json=change, headers=headers)
    assert_problem(refused, 403, "forbidden")
    assert client.get(f"/classes/{other['id']}").json()["start_time"] == "08:00"
    assert_problem(raw_client.delete(f"/classes/{mine['id']}", headers=headers), 403, "forbidden")
    assert client.delete(f"/classes/{mine['id']}").status_code == 204
