# 049. OpenTelemetry tracing into Grafana Tempo

- Status: Accepted
- Date: 2026-11-28
- Adds the tracing part of CLAUDE.md rule 3 (every Python service sends traces to Tempo); extends the monitoring stack of [decision 014](014-monitoring-stack.md).

## Context

A request to the portal crosses several services: the gateway, then for example
attendance-service, which calls schedule-service and curriculum-service, and every service checks
the token against the public key of auth-service. Metrics (decision 014) show that a service is
slow or failing, not where one request spent its time or which call failed. During a region move,
services also answer from different regions for a few minutes (decision 045).

## Decision

1. **Every Python service sends traces with OpenTelemetry.** One shared file `app/tracing.py`
   (copied, like `auth.py`, decision 024) sets up the SDK: FastAPI server spans and httpx client
   spans, so a call from one service to another joins the same trace (W3C `traceparent` header).
   `/health`, `/ready` and `/metrics` (probes and scrapes) are not traced. The service name and
   the pod's node are span attributes.
2. **Export over OTLP/HTTP** to `OTEL_EXPORTER_OTLP_ENDPOINT`. Without that variable (tests,
   `make dev`) tracing is off and nothing is imported. The charts set it to Tempo.
3. **Grafana Tempo** (chart `grafana/tempo`, single binary, pinned version) runs in the
   `monitoring` namespace on the platform node, with local storage and 24 h retention. It is
   installed by `make monitoring-up`, and Grafana gets it as a data source, so traces open next
   to the dashboards.
4. The web UIs (static nginx) are not traced, as they have no `/metrics` either (rule 3).

## Why

- OpenTelemetry is the vendor-neutral standard; the same code could send to Jaeger or a cloud
  backend by changing one variable.
- Tempo, not Jaeger: we already run Grafana, so traces, metrics and the carbon dashboard are in
  one UI, and Tempo stores traces on a local volume with no database.
- Auto-instrumentation of FastAPI and httpx covers every route and every service-to-service call
  without touching the handlers.
- One copied file keeps each service independent (decision 001), and a test keeps the
  copies equal.

## Trade-offs

- Each service gets five more dependencies and a little CPU for the spans; the export is batched
  in the background.
- Tempo is one more pod on the platform node (about 100–300 MB of memory).
- Database calls are not traced (no SQLAlchemy instrumentation): the server span shows their time
  together. Add it if a slow query must be found.
- Traces are kept 24 h only, enough to look at a demo or a test run.
