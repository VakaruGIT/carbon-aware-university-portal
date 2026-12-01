"""Holidays (decision 052): the admin sets a first day and a number of days; every login reads
them, also "which holidays cover this day" for the check-in."""

import pytest
from conftest import make_token
from test_api import assert_problem


def bearer(role: str) -> dict:
    return {"Authorization": f"Bearer {make_token(role)}"}


def add(client, name: str, start: str, days: int) -> dict:
    response = client.post("/holidays", json={"name": name, "start_date": start, "days": days})
    assert response.status_code == 201, response.text
    return response.json()


def test_a_holiday_is_a_first_day_and_a_number_of_days(client):
    created = add(client, "Winter break", "2026-12-21", 14)
    assert (created["start_date"], created["end_date"], created["days"]) == (
        "2026-12-21",
        "2027-01-03",
        14,
    )
    one_day = add(client, "Unification Day", "2027-01-24", 1)
    assert one_day["end_date"] == "2027-01-24"


def test_the_list_is_ordered_by_first_day_and_date_gives_only_the_covering_ones(client):
    add(client, "Later", "2027-01-24", 1)
    add(client, "Winter break", "2026-12-21", 14)
    names = [h["name"] for h in client.get("/holidays").json()["items"]]
    assert names == ["Winter break", "Later"]
    for day, expected in [
        ("2026-12-20", []),
        ("2026-12-21", ["Winter break"]),  # first day counts
        ("2027-01-03", ["Winter break"]),  # last day counts
        ("2027-01-04", []),
        ("2027-01-24", ["Later"]),
    ]:
        page = client.get(f"/holidays?date={day}").json()
        assert [h["name"] for h in page["items"]] == expected, day
        assert page["total"] == len(expected)


@pytest.mark.parametrize("days", [0, 61])
def test_days_must_be_between_1_and_60(client, days):
    body = {"name": "Too long", "start_date": "2026-12-21", "days": days}
    assert_problem(client.post("/holidays", json=body), 422, "validation_error")


def test_patch_moves_or_shortens_a_holiday(client):
    created = add(client, "Winter break", "2026-12-21", 14)
    url = f"/holidays/{created['id']}"
    shorter = client.patch(url, json={"days": 7}).json()
    assert (shorter["start_date"], shorter["end_date"]) == ("2026-12-21", "2026-12-27")
    moved = client.patch(url, json={"start_date": "2026-12-28"}).json()
    assert (moved["end_date"], moved["days"]) == ("2027-01-03", 7)  # keeps its length
    assert client.delete(url).status_code == 204
    assert client.get("/holidays").json()["total"] == 0


@pytest.mark.parametrize("role", ["teacher", "student"])
def test_only_an_admin_writes_holidays_every_login_reads_them(raw_client, client, role):
    created = add(client, "Winter break", "2026-12-21", 14)
    headers = bearer(role)
    assert raw_client.get("/holidays", headers=headers).status_code == 200
    body = {"name": "Mine", "start_date": "2026-12-01", "days": 1}
    assert_problem(raw_client.post("/holidays", json=body, headers=headers), 403, "forbidden")
    url = f"/holidays/{created['id']}"
    assert raw_client.patch(url, json={"days": 1}, headers=headers).status_code == 403
    assert raw_client.delete(url, headers=headers).status_code == 403


def test_reading_holidays_needs_a_login(raw_client):
    assert raw_client.get("/holidays").status_code == 401
