"""When the night's scan runs (decision 042)."""

from datetime import UTC, datetime, time

import pytest

from app.window import Trigger, decide, night_start

START, END, DEADLINE, GREEN = time(22), time(6), time(5), 200.0


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("now", "begin"),
    [
        (at(21, 21, 59), None),
        (at(21, 22), at(21, 22)),
        (at(22, 3), at(21, 22)),  # after midnight: the night that began yesterday
        (at(22, 5, 59), at(21, 22)),
        (at(22, 6), None),
        (at(22, 12), None),
    ],
)
def test_night_window_spans_midnight(now, begin):
    assert night_start(now, START, END) == begin


def scan(now, carbon, scanned=False):
    return decide(now, scanned, carbon, START, END, DEADLINE, GREEN)


def test_green_starts_the_scan():
    assert scan(at(21, 23), 150.0) == Trigger.GREEN
    assert scan(at(21, 23), 200.0) == Trigger.GREEN  # at the threshold counts


def test_dirty_grid_waits_until_the_deadline():
    assert scan(at(22, 2), 450.0) is None
    assert scan(at(22, 5), 450.0) == Trigger.DEADLINE


def test_carbon_service_down_waits_for_the_deadline():
    assert scan(at(21, 23), None) is None
    assert scan(at(22, 5, 30), None) == Trigger.DEADLINE


def test_once_per_night_and_never_by_day():
    assert scan(at(22, 5), 100.0, scanned=True) is None
    assert scan(at(22, 12), 10.0) is None
