"""The model on the data the demo uses (decision 042): the seed's 6 planted weeks, with the
default contamination and the real scan window."""

import uuid
from collections import Counter
from datetime import UTC, date, datetime

import pytest
from seed_data import planted, seed

from app import config, model
from app.features import build_rows
from app.scan import history_start

SEEDED_ON = date(2026, 11, 21)  # a Saturday: the 6 weeks are 5 Oct - 13 Nov


def flagged(scan_at: datetime, namespace: str) -> Counter:
    records, pattern = planted(SEEDED_ON, uuid.uuid5(uuid.NAMESPACE_DNS, namespace))
    window = [r for r in records if history_start(scan_at) <= r.opened_at < scan_at]
    rows = build_rows(window)
    assert len(rows) == 1800  # 300 students x 6 courses, every week inside the window
    students = {str(f.row.student_id) for f in model.find(rows, config.contamination())}
    return Counter(pattern[s] for s in students)


@pytest.mark.parametrize("day", [22, 24, 27])  # Sunday, Tuesday, Friday night
def test_all_planted_students_are_found_with_few_others(day):
    found = flagged(datetime(2026, 11, day, 3, 0, tzinfo=UTC), "cluster-a")
    assert {p: found[p] for p in seed.PLANTED} == {p: 3 for p in seed.PLANTED}  # 12 of 12
    assert found[seed.Pattern.NORMAL] <= 8  # of 288: students whose attendance really is low


def test_ids_do_not_change_the_result():
    """Another cluster has other UUIDs; the rows go into the forest ordered by figures only."""
    at = datetime(2026, 11, 22, 3, 0, tzinfo=UTC)
    assert flagged(at, "cluster-a") == flagged(at, "cluster-b")


def test_the_window_starts_on_a_monday_six_weeks_back():
    assert history_start(datetime(2026, 11, 22, 3, 0, tzinfo=UTC)) == datetime(
        2026, 10, 5, tzinfo=UTC
    )
