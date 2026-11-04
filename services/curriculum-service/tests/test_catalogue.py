"""Part 3 of step 25: programmes, subjects and semesters (decision 031)."""

import uuid

import pytest
from conftest import make_token

PROBLEM = "application/problem+json"
BCS = {"code": "BCS", "name": "Computer Science", "degree": "bachelor", "semesters": 6,
       "ects_total": 180}  # fmt: skip
WINTER = {"name": "Winter 2026/27", "start_date": "2026-10-01", "end_date": "2027-01-31"}


def create(client, collection: str, body: dict) -> dict:
    response = client.post(f"/{collection}", json=body)
    assert response.status_code == 201, response.text
    assert response.headers["location"] == f"/{collection}/{response.json()['id']}"
    return response.json()


def subject_body(programme_id: str, code: str = "BCS-1-03", semester_number: int = 1) -> dict:
    return {"code": code, "name": "Databases", "ects": 5, "programme_id": programme_id,
            "semester_number": semester_number}  # fmt: skip


def test_create_and_read_each_kind(client):
    programme = create(client, "programmes", BCS)
    subject = create(client, "subjects", subject_body(programme["id"]))
    semester = create(client, "semesters", WINTER)

    for collection, item in (("programmes", programme), ("subjects", subject),
                             ("semesters", semester)):  # fmt: skip
        assert client.get(f"/{collection}/{item['id']}").json() == item
    assert (programme["degree"], subject["ects"]) == ("bachelor", 5)
    assert (semester["start_date"], semester["end_date"]) == ("2026-10-01", "2027-01-31")


def test_subjects_are_filtered_by_programme_and_semester_number(client):
    bcs = create(client, "programmes", BCS)["id"]
    bds = create(client, "programmes", {**BCS, "code": "BDS", "name": "Data Science"})["id"]
    create(client, "subjects", subject_body(bcs, "BCS-1-02"))
    create(client, "subjects", subject_body(bcs, "BCS-1-01"))
    create(client, "subjects", subject_body(bcs, "BCS-2-01", semester_number=2))
    create(client, "subjects", subject_body(bds, "BDS-1-01"))

    listed = client.get("/subjects", params={"programme_id": bcs, "semester_number": 1}).json()
    assert [item["code"] for item in listed["items"]] == ["BCS-1-01", "BCS-1-02"]  # by code
    assert listed["total"] == 2

    first = client.get("/subjects", params={"limit": 3, "offset": 0}).json()
    rest = client.get("/subjects", params={"limit": 3, "offset": 3}).json()
    assert (first["total"], len(first["items"]), len(rest["items"])) == (4, 3, 1)


@pytest.mark.parametrize(
    ("collection", "first", "duplicate", "kind"),
    [
        ("programmes", BCS, {**BCS, "code": "bcs"}, "code_taken"),
        ("semesters", WINTER, {**WINTER, "name": "WINTER 2026/27"}, "name_taken"),
    ],
)
def test_duplicate_code_or_name_is_409_ignoring_case(client, collection, first, duplicate, kind):
    create(client, collection, first)
    response = client.post(f"/{collection}", json=duplicate)
    assert response.status_code == 409
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["type"] == kind
    assert "duplicate key" not in response.text and "uq_" not in response.text


def test_duplicate_subject_code_is_409_even_in_another_programme(client):
    bcs = create(client, "programmes", BCS)["id"]
    bds = create(client, "programmes", {**BCS, "code": "BDS", "name": "Data Science"})["id"]
    create(client, "subjects", subject_body(bcs, "BCS-1-03"))
    response = client.post("/subjects", json=subject_body(bds, "bcs-1-03"))
    assert (response.status_code, response.json()["type"]) == (409, "code_taken")


def test_subject_needs_a_known_programme_and_a_semester_number_inside_it(client):
    unknown = client.post("/subjects", json=subject_body(str(uuid.uuid4())))
    assert (unknown.status_code, unknown.json()["type"]) == (422, "unknown_programme")

    master = create(client, "programmes", {**BCS, "code": "MCC", "degree": "master",
                                           "semesters": 4, "ects_total": 120})  # fmt: skip
    too_far = client.post("/subjects", json=subject_body(master["id"], "MCC-5-01", 5))
    assert (too_far.status_code, too_far.json()["type"]) == (422, "validation_error")
    assert too_far.json()["errors"][0]["field"] == "semester_number"


@pytest.mark.parametrize(
    ("collection", "body"),
    [
        ("programmes", {**BCS, "degree": "phd"}),
        ("programmes", {**BCS, "code": "TOO-LONG-CODE"}),
        ("semesters", {**WINTER, "end_date": "2026-09-01"}),
    ],
)
def test_impossible_values_are_422(client, collection, body):
    response = client.post(f"/{collection}", json=body)
    assert (response.status_code, response.json()["type"]) == (422, "validation_error")


@pytest.mark.parametrize("role", ["student", "teacher"])
def test_only_admins_write_but_every_login_reads(client, raw_client, role):
    programme = create(client, "programmes", BCS)
    raw_client.headers["Authorization"] = f"Bearer {make_token(role)}"

    for collection, body in (("programmes", {**BCS, "code": "BDS"}), ("semesters", WINTER),
                             ("subjects", subject_body(programme["id"]))):  # fmt: skip
        response = raw_client.post(f"/{collection}", json=body)
        assert (response.status_code, response.json()["type"]) == (403, "forbidden")
    assert raw_client.get(f"/programmes/{programme['id']}").status_code == 200
    assert raw_client.get("/subjects").status_code == 200


def test_reads_need_a_login(raw_client):
    for path in ("/programmes", "/subjects", "/semesters"):
        assert raw_client.get(path).status_code == 401


def test_unknown_id_is_404(client):
    response = client.get(f"/semesters/{uuid.uuid4()}")
    assert (response.status_code, response.json()["type"]) == (404, "not_found")
