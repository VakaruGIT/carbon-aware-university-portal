# Architecture Decisions

One file per decision: `NNN-short-title.md`. A decision is written **before** the code
that implements it. Accepted decisions are never rewritten — a new decision
supersedes the old one (set the old one's status to `Superseded by NNN`).

| #   | Decision                                                                                                                | Status                                  |
| --- | ----------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| 001 | [Microservices in one monorepo](001-microservices-monorepo.md)                                                          | Accepted                                |
| 002 | [Python + FastAPI for services](002-python-fastapi.md)                                                                  | Accepted                                |
| 003 | [Local k3d cluster, regions as node labels](003-k3d-regions-as-node-labels.md)                                          | Accepted                                |
| 004 | [Helm for all deployments](004-helm.md)                                                                                 | Accepted                                |
| 005 | [Energy-Charts as carbon and price source](005-energy-charts-data-source.md)                                            | Accepted                                |
| 006 | [Region score and anti-flapping rules](006-region-score-anti-flapping.md)                                               | Accepted                                |
| 007 | [Only stateless services move](007-stateless-moves-stateful-home.md)                                                    | Accepted, critical part replaced by 037 |
| 008 | [Estimate energy from CPU usage instead of Kepler](008-energy-estimation-not-kepler.md)                                 | Accepted                                |
| 009 | [GitHub Actions CI + self-hosted runner CD](009-ci-cd-github-actions.md)                                                | Accepted, branch flow replaced by 033   |
| 010 | [RabbitMQ instead of Kafka](010-rabbitmq-not-kafka.md)                                                                  | Accepted                                |
| 011 | [Plain Python scheduler loop, no CRD/KEDA yet](011-plain-scheduler-loop.md)                                             | Accepted                                |
| 012 | [HTTP/REST (JSON) between services, not gRPC](012-http-rest-between-services.md)                                        | Accepted                                |
| 013 | [One Postgres container, one database per service](013-postgres-one-instance-db-per-service.md)                         | Accepted                                |
| 014 | [Monitoring: kube-prometheus-stack, persistent Prometheus](014-monitoring-stack.md)                                     | Accepted                                |
| 015 | [PostgreSQL: own chart on the official image](015-postgres-own-chart.md)                                                | Accepted                                |
| 016 | [Showcase page in the demo service](016-showcase-ui.md)                                                                 | Accepted                                |
| 017 | [API conventions for the portal services](017-api-conventions.md)                                                       | Accepted                                |
| 018 | [Data access: SQLAlchemy 2, psycopg 3, Alembic](018-data-access-sqlalchemy-alembic.md)                                  | Accepted                                |
| 019 | [auth-service: RS256 JWT, stored refresh tokens, argon2id](019-auth-service-jwt.md)                                     | Accepted                                |
| 020 | [CI: on PRs only changed services](020-ci-affected-services-only.md)                                                    | Superseded by 023                       |
| 021 | [class-service (now schedule-service, 029): rooms and classes, teacher checked in people-service](021-class-service.md) | Accepted                                |
| 022 | [Teacher UI: React + nginx, auth-service reached through the UI's own proxy](022-teacher-ui.md)                         | Accepted                                |
| 023 | [CI: check and build web UIs next to the Python services](023-ci-node-uis.md)                                           | Accepted                                |
| 024 | [Shared JWT check (`auth.py`) in people-service and class-service](024-shared-jwt-check.md)                             | Accepted, student reads changed by 036  |
| 025 | [Gateway: Traefik Ingress routes `/api/<service>`, HTTPS at the edge](025-gateway.md)                                   | Accepted                                |
| 026 | [Student UI: a copy of the Teacher UI, role settings in one file](026-student-ui.md)                                    | Accepted, pure-copy rule changed by 035 |
| 027 | [`make seed`: many test users through the service APIs](027-make-seed.md)                                               | Accepted, password part replaced by 028 |
| 028 | [Seed password chosen at seed time, existing seed logins reset](028-seed-password-choice.md)                            | Accepted                                |
| 029 | [Rename class-service to schedule-service](029-schedule-service.md)                                                     | Accepted                                |
| 030 | [One seed for the whole app, unique names, `@example.com`](030-one-seed.md)                                             | Accepted                                |
| 031 | [curriculum-service: programmes, subjects, semesters, courses, enrolments](031-curriculum-service.md)                   | Accepted                                |
| 032 | [schedule-service: classes belong to a course, no overlaps, 180-minute sessions](032-schedule-on-courses.md)            | Accepted                                |
| 033 | [Squash merge into `main`](033-squash-merge.md)                                                                         | Accepted                                |
| 034 | [Design system: RMO look, Tailwind v4 and shadcn/ui in the React UIs](034-design-system.md)                             | Accepted                                |
| 035 | [Student pages: per-UI pages, one combined read per owning service](035-student-pages.md)                               | Accepted                                |
| 036 | [Students read only their own records, enrolments and overview](036-students-read-own-data.md)                          | Accepted                                |
| 037 | [Critical services: a pinned anchor Deployment next to the carbon-aware one](037-critical-anchor-deployment.md)         | Accepted                                |
| 038 | [attendance-service: rotating HMAC-signed QR codes, roster copied at open](038-attendance-service.md)                   | Accepted, amended by 041                |
| 039 | [Teacher attendance page: QR shown with `qrcode.react`, writes through the session](039-teacher-attendance-page.md)     | Accepted, amended by 041                |
| 040 | [Student check-in: the QR holds a link, student login kept across tabs, phone test mode](040-student-check-in-page.md)  | Accepted                                |
| 041 | [Check-in screen with names; teachers read only their own sessions' check-ins](041-check-in-names-and-teacher-scope.md) | Accepted                                |

## Template

```markdown
# NNN. Title

- Status: Proposed | Accepted | Superseded by NNN
- Date: YYYY-MM-DD

## Context

What problem or force makes this decision necessary?

## Decision

What we do.

## Why

Reasons, including alternatives considered and why they lost.

## Trade-offs

What we give up / risks / when to revisit.
```
