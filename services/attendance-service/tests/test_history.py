"""The attendance history of decision 042: the bulk read and the seed's import."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from conftest import make_token

NOW = datetime(2027, 1, 15, 8, 0, tzinfo=UTC)  # the `clock` fixture's instant


def bearer(role: str) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=str(uuid.uuid4()))}"}


def iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


@pytest.fixture
def import_on(monkeypatch):
    monkeypatch.setenv("ALLOW_HISTORY_IMPORT", "true")


def past(opened_at: datetime, roster: list[str], present: dict[str, int]) -> dict:
    """A past session; `present` maps a student to the minutes after opening they checked in."""
    return {
        "class_id": str(uuid.uuid4()),
        "course_id": str(uuid.uuid4()),
        "teacher_id": str(uuid.uuid4()),
        "opened_at": iso(opened_at),
        "roster": roster,
        "check_ins": [
            {"student_id": s, "checked_at": iso(opened_at + timedelta(minutes=m))}
            for s, m in present.items()
        ],
    }


def records(client, start: datetime, end: datetime | None = None, **params) -> dict:
    query = {"from": iso(start), **({"to": iso(end)} if end else {}), **params}
    response = client.get("/records", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def test_import_is_off_by_default(client, clock):
    a = str(uuid.uuid4())
    body = {"sessions": [past(NOW - timedelta(days=7), [a], {a: 1})]}
    response = client.post("/history", json=body)
    assert response.status_code == 403
    assert response.json()["type"] == "history_import_off"


@pytest.mark.parametrize("role", ["teacher", "student"])
def test_only_admin_imports_and_reads(client, clock, import_on, role):
    a = str(uuid.uuid4())
    body = {"sessions": [past(NOW - timedelta(days=7), [a], {})]}
    assert client.post("/history", json=body, headers=bearer(role)).status_code == 403
    response = client.get("/records", params={"from": iso(NOW)}, headers=bearer(role))
    assert response.status_code == 403


def test_imported_sessions_come_back_as_records(client, clock, import_on):
    a, b = sorted(str(uuid.uuid4()) for _ in range(2))
    old, new = NOW - timedelta(days=14), NOW - timedelta(days=7)
    body = {"sessions": [past(new, [a, b], {a: 3}), past(old, [a, b], {a: 0, b: 12})]}
    response = client.post("/history", json=body)
    assert response.status_code == 201, response.text
    assert response.json() == {"added": 2, "existing": 0}

    page = records(client, NOW - timedelta(days=30))
    assert page["total"] == 4
    rows = [
        (r["opened_at"], r["student_id"], r["present"], r["minutes_late"]) for r in page["items"]
    ]
    assert rows == [  # oldest first; absent has no lateness
        (iso(old), a, True, 0.0),
        (iso(old), b, True, 12.0),
        (iso(new), a, True, 3.0),
        (iso(new), b, False, None),
    ]
    # The window is [from, to): only the older session.
    assert records(client, NOW - timedelta(days=30), NOW - timedelta(days=10))["total"] == 2
    # Paging keeps the order.
    assert [r["student_id"] for r in records(client, old, limit=1, offset=1)["items"]] == [b]


def test_the_same_session_twice_is_skipped(client, clock, import_on):
    a = str(uuid.uuid4())
    session = past(NOW - timedelta(days=7), [a], {a: 1})
    assert client.post("/history", json={"sessions": [session]}).json()["added"] == 1
    again = client.post("/history", json={"sessions": [session, session]})
    assert again.json() == {"added": 0, "existing": 2}
    assert records(client, NOW - timedelta(days=30))["total"] == 1


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ("not_on_roster", "not_on_roster"),
        ("twice", "already_checked_in"),
        ("after_close", "validation_error"),
        ("future", "validation_error"),
    ],
)
def test_bad_history_stores_nothing(client, clock, import_on, change, error):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    good = past(NOW - timedelta(days=14), [a], {a: 1})
    bad = past(NOW - timedelta(days=7), [a], {a: 1})
    if change == "not_on_roster":
        bad["check_ins"][0]["student_id"] = b
    elif change == "twice":
        bad["check_ins"].append(dict(bad["check_ins"][0]))
    elif change == "after_close":
        bad["check_ins"][0]["checked_at"] = iso(NOW - timedelta(days=7) + timedelta(minutes=15))
    else:
        bad = past(NOW - timedelta(minutes=5), [a], {})  # still open at NOW
    response = client.post("/history", json={"sessions": [good, bad]})
    assert response.status_code == 422
    assert response.json()["type"] == error
    assert records(client, NOW - timedelta(days=30))["total"] == 0


def test_a_time_without_zone_is_refused(client, clock, import_on):
    a = str(uuid.uuid4())
    session = past(NOW - timedelta(days=7), [a], {})
    session["opened_at"] = "2027-01-08T08:00:00"
    assert client.post("/history", json={"sessions": [session]}).status_code == 422


def test_open_sessions_are_not_records_yet(client, clock, others, import_on):
    """A student who has not checked in yet is not absent: only finished sessions count."""
    a = str(uuid.uuid4())
    client.post("/history", json={"sessions": [past(NOW - timedelta(days=7), [a], {a: 1})]})
    lesson = others.add_class(str(uuid.uuid4()), [a])
    assert client.post("/sessions", json={"class_id": lesson["id"]}).status_code == 201
    assert records(client, NOW - timedelta(days=30), NOW + timedelta(hours=1))["total"] == 1
    clock.advance(16 * 60)  # the 15 minutes are over: now it is a record
    assert records(client, NOW - timedelta(days=30), NOW + timedelta(hours=1))["total"] == 2


def test_a_concurrent_duplicate_is_409_and_stores_nothing(client, clock, import_on, monkeypatch):
    """Two imports at once: both pass the "already stored?" read, the database stops the second."""
    from app import history

    a = str(uuid.uuid4())
    session = past(NOW - timedelta(days=7), [a], {})
    assert client.post("/history", json={"sessions": [session]}).status_code == 201
    real = history.select

    def blind_select(*columns):  # the second import does not see the first one's row
        query = real(*columns)
        return (
            query.where(False) if columns and columns[0] is history.ClassSession.class_id else query
        )

    monkeypatch.setattr(history, "select", blind_select)
    response = client.post("/history", json={"sessions": [session]})
    assert response.status_code == 409 and response.json()["type"] == "history_conflict"
    monkeypatch.setattr(history, "select", real)
    assert records(client, NOW - timedelta(days=30))["total"] == 1
