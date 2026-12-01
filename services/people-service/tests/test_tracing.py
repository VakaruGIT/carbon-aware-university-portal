"""Tracing (decision 049): off without an endpoint; on, a request gives a server span, /health
gives none, and an httpx call to another service carries the trace (W3C traceparent).
app/tracing.py is the same file in every Python service (deploy/tests checks the copies)."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import tracing


def test_off_without_an_endpoint(monkeypatch):
    monkeypatch.delenv(tracing.ENDPOINT, raising=False)
    assert tracing.setup(FastAPI(), "people-service") is False


class OtherService(BaseHTTPRequestHandler):
    """A stand-in for the next service on 127.0.0.1: keeps the headers it got."""

    received: list[dict] = []

    def do_GET(self) -> None:  # noqa: N802 (the name http.server expects)
        OtherService.received.append(dict(self.headers))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


def test_request_spans_and_the_trace_goes_on_to_the_next_service():
    server = HTTPServer(("127.0.0.1", 0), OtherService)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    other = f"http://127.0.0.1:{server.server_port}/courses"
    app = FastAPI()

    @app.get("/students")
    def students() -> dict:
        with httpx.Client() as http:  # a real transport, as in the cluster
            http.get(other)
        return {}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict:
        return {"status": "ok"}

    exporter = InMemorySpanExporter()
    try:
        assert tracing.setup(app, "people-service", exporter=exporter) is True
        client = TestClient(app)
        client.get("/health")
        client.get("/ready")
        assert exporter.get_finished_spans() == ()  # probes are not traced
        assert client.get("/students").status_code == 200
    finally:
        HTTPXClientInstrumentor().uninstrument()
        server.shutdown()

    spans = exporter.get_finished_spans()
    incoming = next(s for s in spans if s.kind.name == "SERVER")
    outgoing = next(s for s in spans if s.kind.name == "CLIENT")
    assert incoming.resource.attributes["service.name"] == "people-service"
    assert outgoing.context.trace_id == incoming.context.trace_id  # one trace across services
    (headers,) = OtherService.received
    assert f"{incoming.context.trace_id:032x}" in headers["traceparent"]
