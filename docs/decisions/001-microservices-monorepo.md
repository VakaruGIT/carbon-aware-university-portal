# 001. Microservices in one monorepo

- Status: Accepted
- Date: 2026-10-20

## Context

The portal will grow into many independent services (classes, attendance, alarms,
scheduling, anomaly detection, auth) built by a team of two. The course requires a
single university GitHub repo, CI/CD and Kubernetes deployment.

## Decision

Each capability is its own microservice (own container, own Helm chart, own data).
All services, charts, CI/CD workflows and docs live in **one repository**:
`services/<name>/`, `deploy/helm/<name>/`, `.github/workflows/`, `docs/`.

## Why

- Microservices let the carbon-aware scheduler move or scale each piece
  independently, and let critical services (alarm, attendance) be treated
  differently from deferrable ones.
- One repo keeps docs, code and deployment in sync (one PR changes all three) and
  matches the course's single-repo submission.
- Many repos (one per service) was rejected: more CI setup and harder cross-service
  changes for 2 people.

## Trade-offs

- CI builds all services on each run; add per-service path filters when the number
  of services grows.
- Services must not import each other's code. Shared code only through a dedicated
  library folder, if ever needed (new decision).
