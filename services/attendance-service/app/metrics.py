"""Prometheus metrics. Docs: services/attendance-service/README.md -> Metrics."""

from enum import StrEnum

from prometheus_client import Counter, Gauge


class CheckInResult(StrEnum):
    """Outcome of one check-in, the `result` label (decision 038)."""

    OK = "ok"
    FORBIDDEN = "forbidden"
    INVALID_CODE = "invalid_code"
    SESSION_CLOSED = "session_closed"
    NOT_ON_ROSTER = "not_on_roster"
    ALREADY_CHECKED_IN = "already_checked_in"


REQUESTS = Counter(
    "attendance_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/sessions/{session_id}), never a real id
UP = Gauge("attendance_up", "1 when the last database check worked")
CHECK_INS = Counter("attendance_check_ins_total", "Check-in attempts", ["result"])
SESSIONS_OPENED = Counter("attendance_sessions_opened_total", "Sessions opened")
