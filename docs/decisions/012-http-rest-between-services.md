# 012. HTTP/REST (JSON) between services, not gRPC

- Status: Accepted; the AI scan is one HTTP read, not a RabbitMQ job ([042](042-anomaly-service.md))
- Date: 2026-10-20

## Context

Services must call each other (e.g. attendance-service checks a student in
people-service, every service verifies tokens from auth-service), and the React UIs
must call the backend. Options: REST over HTTP with JSON, or gRPC (HTTP/2 +
Protocol Buffers).

## Decision

- **Synchronous calls:** REST over HTTP with JSON, for both UI → backend and
  service → service. Every service publishes its OpenAPI spec (FastAPI `/docs`).
- **Asynchronous work:** RabbitMQ (decision 010), not direct calls.
- **Encryption:** HTTPS (TLS) at the ingress for traffic from outside the cluster.
  Inside the cluster plain HTTP over the cluster network for now; mutual TLS
  (service mesh such as Linkerd) can be added later with a new decision.
- **Auth between services:** the user's JWT is passed along; services verify it
  themselves (no extra round trip to auth-service per request).

## Why

- Browsers cannot call gRPC directly; the UIs would need gRPC-Web plus a proxy
  (Envoy). REST works from React with plain `fetch`.
- One protocol for UI and services = one set of tools, one way to debug (`curl`,
  Swagger UI, browser dev tools).
- FastAPI generates OpenAPI docs and validation for free; gRPC needs `.proto` files,
  code generation in every service and a build step in CI.
- Our traffic is small (a university portal on a laptop cluster). gRPC's speed and
  smaller messages matter at high request rates, which we do not have.
- Prometheus metrics, health checks and ingress routing are simpler with HTTP/JSON.

## Trade-offs

- JSON is bigger and slower than Protobuf; no strict cross-service contract
  checking at build time. Mitigate with OpenAPI specs and pydantic models.
- Revisit gRPC for a specific hot internal path (e.g. high-rate sensor ingestion) if
  it ever becomes a bottleneck — new decision, only for that path.
