"""The service's clock in one place, so tests can move time (code windows, session expiry)."""

import time
from datetime import UTC, datetime


def timestamp() -> float:
    """Seconds since the epoch."""
    return time.time()


def now() -> datetime:
    return datetime.fromtimestamp(timestamp(), UTC)
