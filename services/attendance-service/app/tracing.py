"""OpenTelemetry tracing (decision 049). Shared file: the same in every Python service (a test
in deploy/tests checks the copies).

Off unless OTEL_EXPORTER_OTLP_ENDPOINT is set (tests, `make dev`): then nothing is imported. On:
FastAPI server spans and httpx client spans, so a call to another service joins the same trace
(W3C traceparent header). /health, /ready and /metrics (probes, scrapes) are not traced."""

import os

from fastapi import FastAPI

ENDPOINT = "OTEL_EXPORTER_OTLP_ENDPOINT"
NOT_TRACED = "health,ready,metrics"  # regexes matched against the URL by FastAPI


def enabled() -> bool:
    return bool(os.getenv(ENDPOINT))


def setup(app: FastAPI, service: str, exporter=None) -> bool:
    """Trace `app` and every httpx call of this process. Returns False when tracing is off.
    Tests pass an in-memory `exporter`; in the cluster spans go to OTLP/HTTP (Tempo)."""
    if exporter is None and not enabled():
        return False
    from opentelemetry import trace
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    attributes = {"service.name": service}
    if node := os.getenv("NODE_NAME"):  # Downward API: shows the region node of a moved pod
        attributes["k8s.node.name"] = node
    provider = TracerProvider(resource=Resource.create(attributes))
    if exporter is None:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    else:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls=NOT_TRACED)
    HTTPXClientInstrumentor().instrument(tracer_provider=provider)
    return True
