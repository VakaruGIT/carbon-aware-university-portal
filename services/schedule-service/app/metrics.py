"""Prometheus metrics. Docs: services/schedule-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "schedule_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/classes/{class_id}), never a real id
UP = Gauge("schedule_up", "1 when the last database check worked")
