"""Prometheus metrics. Docs: services/people-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "people_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/students/{student_id}), never a real id
UP = Gauge("people_up", "1 when the last database check worked")
