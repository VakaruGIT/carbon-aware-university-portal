"""Prometheus metrics. Docs: services/auth-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "auth_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/users/{user_id}), never a real id
LOGINS = Counter("auth_logins_total", "Login attempts", ["result"])  # ok | failed
UP = Gauge("auth_up", "1 when the last database check worked")
