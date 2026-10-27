"""Prometheus metrics. Docs: services/class-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "class_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern (/classes/{class_id}), never a real id
UP = Gauge("class_up", "1 when the last database check worked")
