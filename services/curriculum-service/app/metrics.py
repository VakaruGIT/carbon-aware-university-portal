"""Prometheus metrics. Docs: services/curriculum-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "curriculum_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/courses/{course_id}), never a real id
UP = Gauge("curriculum_up", "1 when the last database check worked")
