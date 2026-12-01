"""When an automatic scan runs (decision 048): green periods, and at most 24 h without a scan."""

from datetime import UTC, datetime, timedelta

import pytest

from app.window import Trigger, decide, period_start

EVERY, MAX_GAP, GREEN = timedelta(hours=6), timedelta(hours=24), 200.0


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("now", "begin"),
    [
        (at(21, 0), at(21, 0)),
        (at(21, 5, 59), at(21, 0)),
        (at(21, 6), at(21, 6)),
        (at(21, 13, 30), at(21, 12)),
        (at(21, 23, 59), at(21, 18)),
    ],
)
def test_four_periods_a_day(now, begin):
    assert period_start(now, EVERY) == begin


LAST = at(21, 1)  # the last automatic scan in most tests


def scan(now, carbon, last=LAST):
    return decide(now, last, carbon, EVERY, MAX_GAP, GREEN)


def test_green_starts_a_scan_by_day_too():
    assert scan(at(21, 13), 150.0) == Trigger.GREEN  # midday sun
    assert scan(at(21, 23), 200.0) == Trigger.GREEN  # at the threshold counts


def test_one_scan_per_period():
    assert scan(at(21, 14), 10.0, last=at(21, 12, 30)) is None
    assert scan(at(21, 18), 10.0, last=at(21, 12, 30)) == Trigger.GREEN  # next period


def test_dirty_grid_waits_up_to_24_hours():
    assert scan(at(21, 20), 450.0) is None
    assert scan(at(22, 0, 50), 450.0) is None  # 23 h 50 min
    assert scan(at(22, 1), 450.0) == Trigger.DEADLINE


def test_carbon_service_down_waits_for_the_deadline():
    assert scan(at(21, 13), None) is None
    assert scan(at(22, 1, 10), None) == Trigger.DEADLINE


def test_never_scanned_scans_now():
    assert scan(at(21, 13), 450.0, last=None) == Trigger.DEADLINE
    assert scan(at(21, 13), 100.0, last=None) == Trigger.GREEN
