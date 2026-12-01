"""When an automatic scan runs (decision 048): at most once per period of the day, as soon as the
best region is green enough, and at the latest `max_gap` after the last one. Pure functions, UTC."""

from datetime import datetime, time, timedelta
from enum import StrEnum


class Trigger(StrEnum):
    GREEN = "green"  # the best region was at or below the threshold
    DEADLINE = "deadline"  # no green moment for max_gap (24 h): scanned anyway
    MANUAL = "manual"  # POST /runs (demo); counts for neither rule


AUTOMATIC = [Trigger.GREEN, Trigger.DEADLINE]


def period_start(now: datetime, every: timedelta) -> datetime:
    """Start of the period `now` is in: periods of `every` from 00:00 UTC."""
    midnight = datetime.combine(now.date(), time(), now.tzinfo)
    return midnight + ((now - midnight) // every) * every


def decide(
    now: datetime,
    last_automatic: datetime | None,
    best_carbon: float | None,
    every: timedelta,
    max_gap: timedelta,
    threshold: float,
) -> Trigger | None:
    """The trigger for a scan now, or None. No carbon data (carbon-service down) is not green, so a
    broken grid feed waits for the deadline and never stops the daily scan."""
    if last_automatic is not None and last_automatic >= period_start(now, every):
        return None  # this period had its scan
    if best_carbon is not None and best_carbon <= threshold:
        return Trigger.GREEN
    if last_automatic is None or now - last_automatic >= max_gap:
        return Trigger.DEADLINE  # never green for max_gap (or never scanned): scan anyway
    return None
