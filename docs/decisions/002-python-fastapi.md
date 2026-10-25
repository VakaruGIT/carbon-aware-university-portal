# 002. Python + FastAPI for services

- Status: Accepted
- Date: 2026-10-20

## Context

We need a language both team members know, with good libraries for HTTP APIs,
Kubernetes access, metrics, and later optimisation (timetables) and anomaly
detection.

## Decision

Python 3.12 + FastAPI for all backend services. Dependencies managed with **uv**,
lint/format with **ruff**, tests with **pytest**. JavaScript/React allowed for small
web UIs.

## Why

- Official `kubernetes` client, `prometheus-client`, `httpx`, and later OR-Tools and
  scikit-learn are all first-class in Python.
- FastAPI gives typed request/response models and an OpenAPI (Swagger) UI for free,
  which doubles as a demo UI.
- uv is fast and gives reproducible lock files.
- Go/Java were rejected: slower to write for this team, no benefit at our scale.

## Trade-offs

- Python images and memory use are larger than Go; acceptable on a local cluster.
