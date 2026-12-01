"""Prometheus metrics. Docs: services/anomaly-service/README.md -> Metrics."""

from prometheus_client import Counter, Gauge

REQUESTS = Counter(
    "anomaly_requests_total", "Requests served", ["method", "route", "status"]
)  # route is the pattern, never a real id
UP = Gauge("anomaly_up", "1 when the last database check worked")
SCANS = Counter("anomaly_scans_total", "Scans finished", ["trigger"])
SCAN_FAILURES = Counter("anomaly_scan_failures_total", "Scans that stopped on an error")
ROWS_SCORED = Gauge("anomaly_rows_scored", "Student-course rows scored by the last scan")
WARNINGS = Gauge("anomaly_warnings", "Warnings of the last scan")
REASON_FALLBACKS = Counter(
    "anomaly_reason_fallbacks_total", "Warnings that kept the template reason (LLM off or failed)"
)
REASONS = Counter(
    "anomaly_reasons_total", "Reasons stored with a warning, by who wrote them", ["source"]
)  # source: llm or template; the dashboard's proof that the LLM writes them (decision 042)
SCAN_SECONDS = Gauge("anomaly_scan_seconds", "How long the last scan took")
SCAN_CARBON = Gauge(
    "anomaly_scan_carbon_gco2_kwh", "Carbon intensity of the region the last scan ran in"
)
LAST_SCAN = Gauge("anomaly_last_scan_timestamp_seconds", "When the last scan finished")
SCAN_ENERGY = Gauge(
    "anomaly_scan_energy_kwh", "Energy of the last scan, measured with CodeCarbon (decision 047)"
)
SCAN_EMISSIONS = Gauge(
    "anomaly_scan_emissions_grams", "CO2 of the last scan: its energy x its region's intensity"
)
