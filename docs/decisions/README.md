# Architecture Decisions

One file per decision: `NNN-short-title.md`. A decision is written **before** the code that
implements it. Accepted decisions are never rewritten — a new decision supersedes the old one (set
the old one's status to `Superseded by NNN`). Each line below is the decision in one sentence; the
file has the context, the alternatives and the trade-offs.

## Carbon-aware platform

| #   | Decision                                                                                                                                                                               | Status                                      |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 003 | [Regions are labelled nodes of one local k3d cluster](003-k3d-regions-as-node-labels.md), because real multi-region hardware is out of reach.                                          | Accepted                                    |
| 005 | [Energy-Charts is the data source](005-energy-charts-data-source.md): one free API gives prices and the generation mix we compute carbon from.                                         | Accepted, one client                        |
| 006 | [Regions are ranked by 70% carbon, 30% price](006-region-score-anti-flapping.md), and a move needs a clear gap and a minimum stay, so workloads do not flap.                           | Accepted, per class by 045                  |
| 007 | [Only stateless services move](007-stateless-moves-stateful-home.md); databases and other state stay in their home region.                                                             | Accepted, critical part by 055              |
| 008 | [Energy is estimated from CPU and memory use](008-energy-estimation-not-kepler.md), not measured with Kepler, which has no access to power sensors on k3d in Docker.                   | Accepted, scan energy also by 047           |
| 011 | [The region-scheduler is a plain Python loop](011-plain-scheduler-loop.md), not a custom operator or KEDA: simple to read, test and explain.                                           | Accepted, global policy by 045              |
| 014 | [Monitoring is kube-prometheus-stack](014-monitoring-stack.md) on the platform node, with Prometheus data kept on a volume.                                                            | Accepted, traces by 049, ports on 127.0.0.1 |
| 049 | [Every Python service sends OpenTelemetry traces to Grafana Tempo](049-opentelemetry-tracing-tempo.md), shown in the same Grafana as the dashboards.                                   | Accepted                                    |
| 016 | [A showcase page in the demo service](016-showcase-ui.md) shows the regions on a map and lets the presenter force a move.                                                              | Accepted                                    |
| 045 | [Services follow the best region in waves, by move class](045-move-classes-and-staggered-moves.md): batch work first and on small wins, the login service last and only on clear wins. | Accepted                                    |
| 037 | [A critical service keeps a pinned copy](037-critical-anchor-deployment.md) next to its moving copy, so it always runs, whatever the carbon.                                           | Superseded by 055                           |
| 055 | [attendance-service moves like the other services](055-attendance-moves-without-anchor.md), without a pinned copy; a rolling update keeps replicas ready.                              | Accepted                                    |
| 056 | [A "Fetch fresh data" button starts a poll round now](056-fetch-fresh-data-button.md), as often as the presenter wants, so a region with no data does not wait 15 minutes.             | Accepted                                    |

## Structure and data

| #   | Decision                                                                                                                                                           | Status                             |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------- |
| 001 | [Microservices in one repository](001-microservices-monorepo.md): each piece can move on its own, and one repo keeps docs, code and deployment in sync.            | Accepted                           |
| 002 | [Python 3.12 and FastAPI](002-python-fastapi.md) for the backend services, React for small UIs.                                                                    | Accepted                           |
| 012 | [Services talk REST over HTTP with JSON](012-http-rest-between-services.md), not gRPC; asynchronous work goes through RabbitMQ.                                    | Accepted, AI scan over HTTP (042)  |
| 010 | [RabbitMQ, not Kafka](010-rabbitmq-not-kafka.md), when the first asynchronous service arrives: far lighter for our message volume.                                 | Accepted, not in use (042)         |
| 013 | [One PostgreSQL instance, one database and user per service](013-postgres-one-instance-db-per-service.md): each service owns its data at a fraction of the memory. | Accepted, db renamed by 029        |
| 015 | [PostgreSQL runs from our own small chart](015-postgres-own-chart.md) on the official image, instead of the Bitnami chart and its images.                          | Accepted, one database per service |
| 017 | [One set of API conventions](017-api-conventions.md) (JSON, errors, IDs, time, pagination) for every portal service.                                               | Accepted                           |
| 018 | [SQLAlchemy 2, psycopg 3 and Alembic](018-data-access-sqlalchemy-alembic.md) for data access and migrations in every service.                                      | Accepted                           |

## Portal services and UIs

| #   | Decision                                                                                                                                                                 | Status                                            |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------- |
| 021 | [class-service holds rooms and weekly classes](021-class-service.md) and copies the teacher from the course (decision 032).                                              | Accepted, changed by 024, 029, 030, 032           |
| 031 | [curriculum-service owns programmes, courses and enrolments](031-curriculum-service.md), so the enrolment rule is one local check.                                       | Accepted, student reads by 036                    |
| 032 | [Every class belongs to a course](032-schedule-on-courses.md); schedule-service copies the course's teacher and refuses room or teacher overlaps.                        | Accepted, writers by 050, holidays by 052         |
| 038 | [attendance-service checks in with rotating signed QR codes](038-attendance-service.md) and copies the roster at session start, so check-in needs no other service.      | Accepted, amended by 041, 042, 052                |
| 022 | [The Teacher UI is a static React app behind nginx](022-teacher-ui.md), the template for the other UIs.                                                                  | Accepted, proxy part by 025, changed by 040       |
| 026 | [The Student UI is a copy of the Teacher UI](026-student-ui.md) with the role settings in one file.                                                                      | Accepted, changed by 035, 040                     |
| 035 | [Student pages read from the owning service](035-student-pages.md): one combined read per service, no extra backend.                                                     | Accepted, trade-off closed by 036                 |
| 040 | [The QR code holds a link to the student portal](040-student-check-in-page.md), so a phone camera opens the check-in directly.                                           | Accepted                                          |
| 041 | [The teacher sees who is present and missing](041-check-in-names-and-teacher-scope.md), and reads only their own sessions' check-ins.                                    | Accepted, amends 038, 039                         |
| 042 | [anomaly-service flags unusual attendance with an Isolation Forest](042-anomaly-service.md) when power is green; an LLM writes the reason from numbers only.             | Accepted, run region by 047, timing by 048        |
| 047 | [CodeCarbon measures the energy of each AI scan](047-codecarbon-for-the-ai-scan.md), with our own carbon intensity of the region the scan ran in.                        | Accepted                                          |
| 048 | [The AI scan follows green windows, day and night](048-scan-in-green-windows.md): at most one scan per 6 h as soon as power is green, at the latest 24 h after the last. | Accepted                                          |
| 043 | [The Admin UI is the third copy, with a Users page](043-admin-ui.md); `/api/auth/users` (list, create) is published on the admin host only.                              | Accepted, change and delete by 046, people by 051 |
| 046 | [The Admin UI also changes and deletes logins](046-admin-edits-users.md); `/api/auth/users/{id}` on the admin host only.                                                 | Accepted                                          |
| 051 | [The Admin UI manages students and teachers](051-admin-manages-people.md) on a People tab, through people-service.                                                       | Accepted                                          |
| 052 | [Holidays](052-holidays.md): the admin sets a first day and a number of days in schedule-service; the timetable shows them, no check-in on them.                         | Accepted                                          |
| 053 | [Enter demo is a guided tour](053-guided-demo-tours.md) on the showcase and in each role UI: Next opens a page, highlights one part and explains it.                     | Accepted                                          |

## Security

| #   | Decision                                                                                                                                      | Status                                       |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| 019 | [auth-service issues signed tokens (RS256)](019-auth-service-jwt.md), stores refresh tokens hashed and passwords with argon2id.               | Accepted, login limit by 025                 |
| 024 | [Every service checks the token itself](024-shared-jwt-check.md) with a cached public key, so auth-service is not called on each request.     | Accepted, changed by 030, 032, 036, 042, 050 |
| 025 | [One gateway with an allow-list of routes and HTTPS](025-gateway.md): only published `/api/<service>` paths are reachable from outside.       | Accepted, changed by 029, 040, 043, 046, 054 |
| 036 | [Students read only their own data](036-students-read-own-data.md); teachers and admins read what their role needs.                           | Accepted                                     |
| 050 | [Teachers write only the classes of their own courses](050-teachers-write-own-classes.md); people, rooms and deleting a class are admin work. | Accepted                                     |
| 054 | [Trusted local certificates with mkcert, optional](054-local-certificates-mkcert.md): `make up` prints a hint and continues without it.       | Accepted                                     |

## Delivery

| #   | Decision                                                                                                                                   | Status                                        |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------- |
| 004 | [Helm for every deployment](004-helm.md): our own chart per service, official charts for third-party parts.                                | Accepted, CD by 044                           |
| 009 | [CI on GitHub Actions, CD through a self-hosted runner](009-ci-cd-github-actions.md) that deploys to the local cluster.                    | Accepted, branch flow by 033, CD steps by 044 |
| 020 | [CI checks only the services a pull request changes](020-ci-affected-services-only.md).                                                    | Superseded by 023                             |
| 023 | [CI checks and builds web UIs next to the Python services](023-ci-node-uis.md), with the same changed-only rule.                           | Accepted                                      |
| 044 | [CD pulls CI's images and imports them into k3d](044-cd-pull-and-import.md), with the job's own token: no pull secret, no public packages. | Accepted                                      |

## Project choices

Small choices about how we work, kept for the record.

| #   | Decision                                                                                                              | Status                                      |
| --- | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 027 | [`make seed` creates test users through the service APIs](027-make-seed.md).                                          | Accepted, password by 028, data by 030, 032 |
| 028 | [The seed password is chosen at seed time](028-seed-password-choice.md); nothing is written to the repo.              | Accepted, domain by 030                     |
| 029 | [class-service is renamed schedule-service](029-schedule-service.md), with no change in behaviour.                    | Accepted                                    |
| 030 | [`make seed` is the only source of test data](030-one-seed.md); services start empty.                                 | Accepted, 120 classes by 032                |
| 033 | [Pull requests are squash-merged](033-squash-merge.md): one commit per PR on `main`.                                  | Accepted                                    |
| 034 | [The UIs share the RMO design system](034-design-system.md), built with Tailwind v4 and shadcn/ui.                    | Accepted                                    |
| 039 | [The teacher's attendance page draws the QR code in the browser](039-teacher-attendance-page.md) with `qrcode.react`. | Accepted, changed by 040, 041               |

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
