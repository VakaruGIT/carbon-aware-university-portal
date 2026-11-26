"""A scan end to end and the API rules (decision 042), on a real PostgreSQL."""

import uuid
from datetime import UTC, datetime

import pytest
from conftest import course, make_token

from app import scan
from app.window import Trigger


def bearer(role: str, person_id: str | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(role, person_id=person_id)}"}


@pytest.fixture
def data(others, monkeypatch):
    """Three courses, one with four planted students; contamination high enough to see them."""
    monkeypatch.setenv("CONTAMINATION", "0.05")
    planted = course(odd={0: "fade", 1: "weekday", 2: "streak", 3: "late"}, seed=7)
    others.records = planted + course(seed=2) + course(seed=3)
    return planted


def test_manual_scan_stores_warnings_and_reads_through_the_admin_login(client, clock, data, others):
    response = client.post("/runs")
    assert response.status_code == 201, response.text
    run = response.json()
    assert (run["trigger"], run["region"], run["carbon"]) == ("manual", "west", 150.0)
    assert run["rows_scored"] == 90 and run["flagged"] >= 4
    assert others.logins == 1  # one login, the token reused for every page
    assert "attendance-service/records" in others.calls

    warnings = client.get("/warnings").json()
    assert warnings["total"] == run["flagged"]
    planted = {data[i]["student_id"] for i in range(4)}
    assert planted <= {w["student_id"] for w in warnings["items"]}
    first = warnings["items"][0]
    assert first["reason_source"] == "template"  # no GROQ_API_KEY in tests
    assert set(first["features"]) >= {"rate", "drop", "streak", "weekday_gap", "late"}
    scores = [w["score"] for w in warnings["items"]]
    assert scores == sorted(scores)


def test_metrics_count_who_wrote_each_reason(client, clock, data, others):
    """The dashboard proves the LLM writes the reasons: one count per source (decision 042)."""
    from prometheus_client import REGISTRY

    def count(source: str) -> float:
        return REGISTRY.get_sample_value("anomaly_reasons_total", {"source": source}) or 0.0

    before = {source: count(source) for source in ("llm", "template")}
    run = client.post("/runs").json()
    assert count("template") - before["template"] == run["flagged"]  # no GROQ_API_KEY in tests
    assert count("llm") == before["llm"]
    assert "anomaly_reasons_total" in client.get("/metrics").text


def test_teacher_sees_only_their_own_courses(client, clock, data):
    client.post("/runs")
    teacher = data[0]["teacher_id"]
    own = client.get("/warnings", headers=bearer("teacher", teacher)).json()
    assert own["total"] >= 4 and {w["teacher_id"] for w in own["items"]} == {teacher}
    stranger = client.get("/warnings", headers=bearer("teacher", str(uuid.uuid4()))).json()
    assert stranger["total"] == 0
    by_course = client.get("/warnings", params={"course_id": data[0]["course_id"]}).json()
    assert {w["course_id"] for w in by_course["items"]} == {data[0]["course_id"]}


@pytest.mark.parametrize(
    ("method", "path", "role"),
    [("GET", "/warnings", "student"), ("GET", "/runs", "teacher"), ("POST", "/runs", "teacher")],
)
def test_roles(client, method, path, role):
    response = client.request(method, path, headers=bearer(role, str(uuid.uuid4())))
    assert response.status_code == 403


def test_no_token_is_401(raw_client):
    assert raw_client.get("/warnings").status_code == 401


def test_only_the_latest_run_counts(client, clock, data, others):
    client.post("/runs")
    clock.set(datetime(2026, 11, 22, 2, 0, tzinfo=UTC))  # a later scan
    others.records = course(seed=11)  # a calm course: nothing unusual the bad way
    second = client.post("/runs").json()
    assert client.get("/warnings").json()["total"] == second["flagged"]
    assert client.get("/runs").json()["total"] == 2


def test_attendance_down_stores_nothing(client, clock, data, others):
    others.down.add("attendance-service")
    response = client.post("/runs")
    assert response.status_code == 503
    assert client.get("/runs").json()["total"] == 0


def test_carbon_service_down_still_scans_by_hand(client, clock, data, others):
    others.down.add("carbon-service")
    run = client.post("/runs").json()
    assert (run["region"], run["carbon"]) == (None, None)


def test_a_second_scan_at_once_is_409(client, clock, data, monkeypatch):
    monkeypatch.setattr(scan, "run_scan", lambda *a, **k: (_ for _ in ()).throw(scan.ScanBusy))
    response = client.post("/runs")
    assert response.status_code == 409 and response.json()["type"] == "scan_running"


# --- the night loop ---


def test_loop_scans_once_per_night_when_green(client, clock, data, others):
    clock.set(datetime(2026, 11, 21, 23, 0, tzinfo=UTC))
    assert scan.tick() == Trigger.GREEN
    clock.set(datetime(2026, 11, 22, 2, 0, tzinfo=UTC))
    assert scan.tick() is None  # already scanned tonight
    clock.set(datetime(2026, 11, 22, 23, 0, tzinfo=UTC))
    assert scan.tick() == Trigger.GREEN  # the next night
    assert [r["trigger"] for r in client.get("/runs").json()["items"]] == ["green", "green"]


def test_loop_waits_on_a_dirty_night_then_meets_the_deadline(client, clock, data, others):
    others.carbon = {"west": 420.0, "central": 500.0, "south": 450.0}
    clock.set(datetime(2026, 11, 21, 23, 0, tzinfo=UTC))
    assert scan.tick() is None
    clock.set(datetime(2026, 11, 22, 5, 10, tzinfo=UTC))
    assert scan.tick() == Trigger.DEADLINE
    run = client.get("/runs").json()["items"][0]
    assert (run["trigger"], run["region"], run["carbon"]) == ("deadline", "west", 420.0)


def test_loop_does_nothing_by_day_and_a_manual_scan_is_not_the_nights(client, clock, data):
    clock.set(datetime(2026, 11, 21, 12, 0, tzinfo=UTC))
    assert scan.tick() is None
    client.post("/runs")
    clock.set(datetime(2026, 11, 21, 23, 0, tzinfo=UTC))
    assert scan.tick() == Trigger.GREEN


def test_loop_retries_after_a_failed_read(client, clock, data, others):
    clock.set(datetime(2026, 11, 21, 23, 0, tzinfo=UTC))
    others.down.add("attendance-service")
    assert scan.tick() is None
    others.down.clear()
    assert scan.tick() == Trigger.GREEN


def test_an_expired_admin_token_logs_in_again(client, clock, data, others, monkeypatch):
    from app import clients

    monkeypatch.setattr(clients.admin, "token", "expired")
    assert client.post("/runs").status_code == 201
    assert others.logins == 1


# --- one scan at a time (advisory lock) ---


def test_a_held_lock_makes_the_scan_busy_and_stores_nothing(client, clock, data):
    from sqlalchemy import text

    from app import db

    with db.get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as other:
        assert other.scalar(text("select pg_try_advisory_lock(:k)"), {"k": scan.LOCK_KEY})
        with pytest.raises(scan.ScanBusy):
            scan.run_scan(Trigger.MANUAL, None, None)
        assert client.post("/runs").status_code == 409
        other.execute(text("select pg_advisory_unlock(:k)"), {"k": scan.LOCK_KEY})
    assert client.get("/runs").json()["total"] == 0
    assert client.post("/runs").status_code == 201  # the lock is free again


def test_a_night_scan_another_replica_just_did_is_skipped(client, clock, data):
    night = datetime(2026, 11, 21, 22, 0, tzinfo=UTC)
    clock.set(datetime(2026, 11, 21, 23, 0, tzinfo=UTC))
    scan.run_scan(Trigger.GREEN, None, 100.0, night_begin=night)
    with pytest.raises(scan.ScanBusy):  # re-checked under the lock
        scan.run_scan(Trigger.GREEN, None, 100.0, night_begin=night)
    assert client.get("/runs").json()["total"] == 1


def test_a_failed_unlock_drops_the_connection(monkeypatch):
    class Broken:
        invalidated = False

        def execute(self, *args):
            raise RuntimeError("database gone")

        def invalidate(self):
            self.invalidated = True

    lock = Broken()
    scan.release(lock)
    assert lock.invalidated  # PostgreSQL frees a dropped connection's locks
