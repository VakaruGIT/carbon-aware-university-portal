"""When the night's scan runs (decision 042): inside the night window, once, as soon as the
best region is green enough, or at the deadline. Pure functions, all times UTC."""

from datetime import datetime, time, timedelta
from enum import StrEnum


class Trigger(StrEnum):
    GREEN = "green"  # the best region was at or below the threshold
    DEADLINE = "deadline"  # never green enough tonight
    MANUAL = "manual"  # POST /runs (demo); does not count as the night's scan


def night_start(now: datetime, start: time, end: time) -> datetime | None:
    """Start of the night `now` is in, or None outside the window. Works across midnight."""
    today = datetime.combine(now.date(), start, now.tzinfo)
    candidates = [today, today - timedelta(days=1)]
    length = (datetime.combine(now.date(), end) - datetime.combine(now.date(), start)) % timedelta(
        days=1
    )
    for begin in candidates:
        if begin <= now < begin + length:
            return begin
    return None


def decide(
    now: datetime,
    scanned_tonight: bool,
    best_carbon: float | None,
    start: time,
    end: time,
    deadline: time,
    threshold: float,
) -> Trigger | None:
    """The trigger for a scan now, or None. No carbon data (carbon-service down) waits for the
    deadline, so a broken grid feed never stops the night's scan."""
    begin = night_start(now, start, end)
    if begin is None or scanned_tonight:
        return None
    if best_carbon is not None and best_carbon <= threshold:
        return Trigger.GREEN
    due = begin + (
        datetime.combine(begin.date(), deadline) - datetime.combine(begin.date(), start)
    ) % timedelta(days=1)
    return Trigger.DEADLINE if now >= due else None
