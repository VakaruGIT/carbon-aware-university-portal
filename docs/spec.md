# Project Specification

## 1. Intent

The **RMO University Portal**: a **carbon-aware university portal** running on Kubernetes, for
the (fictional) RMO University. The platform watches the
electricity grid of 3 European regions and automatically moves its workloads to the
region where electricity is currently cleanest (and cheapest). On top of this platform
we build the portal's microservices: class management, QR-code attendance, sensor
alarms, scheduling and attendance anomaly detection.

The project is built in stages:

- **Stage 1 — MVP platform (done except CD, roadmap step 11):** Docker, Kubernetes (k3d), CI/CD (GitHub
  Actions), monitoring (Prometheus + Grafana), live carbon and price data,
  region-shifting scheduler, demo workload.
- **Stage 2 — minimal portal (current):** auth-service, people-service, schedule-service,
  curriculum-service (planned: programmes, subjects, semesters, courses, enrolments),
  PostgreSQL, teacher UI (features P1–P5).
- **Stage 3+ — more portal services (planned)**, each added as a microservice with its own
  decision file (attendance, alarm, scheduling, anomaly, notification; features L1–L5).

## 2. Regions

| Region  | Grid followed | Price zone |
| ------- | ------------- | ---------- |
| west    | France        | FR         |
| central | Germany       | DE-LU      |
| south   | Spain         | ES         |

Regions are abstract: locally they are k3d nodes; in a real cloud they would be
separate clusters (see [decision 003](decisions/003-k3d-regions-as-node-labels.md)).

## 3. Features (Stage 1)

| ID  | Feature                                                                                                         |
| --- | --------------------------------------------------------------------------------------------------------------- |
| F1  | Collect live carbon intensity (gCO2/kWh) per region, computed from the generation mix (Energy-Charts).          |
| F2  | Collect live day-ahead electricity price (EUR/MWh) per region.                                                  |
| F3  | Rank regions by a score: 70% carbon, 30% price (configurable).                                                  |
| F4  | Automatically move carbon-aware workloads to the best region, with anti-flapping rules.                         |
| F5  | Demo override: force carbon/price per region for presentations; clear to go back to live data.                  |
| F6  | Fall back to the last cached value when the data API fails; show data age.                                      |
| F7  | Estimate energy (W) and emissions (gCO2/h) per workload and per region.                                         |
| F8  | Grafana dashboard: carbon and price per region, current region per workload, move history, estimated emissions. |
| F9  | CI: lint, tests and image build on every PR and push to main; push images to GHCR from main.                    |
| F10 | CD: deploy to the local cluster automatically after CI succeeds on main (planned, roadmap step 11).             |
| F11 | One-command local setup: `make up` (cluster, PostgreSQL, monitoring, all services).                             |

## 4. Features (Stage 2 and later)

**Stage 2 — minimal portal**

| ID  | Feature                                                                                                                                                                                                                                                                                                                                                | Service          |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------- |
| P1  | Login / logout with roles: student, teacher, admin (JWT); people-service and schedule-service check the token themselves: reads for any login, writes for teacher and admin (decision 024); a student reads only their own student record, enrolments and overview (decision 036)                                                                      | auth-service     |
| P2  | Store and manage students and teachers                                                                                                                                                                                                                                                                                                                 | people-service   |
| P3  | Store and manage classes and rooms (weekly class: teacher, room, weekday, times; teacher checked in people-service; planned, decision 032: a class belongs to a course, no room or teacher overlap in a semester, 180-minute sessions)                                                                                                                 | schedule-service |
| P4  | Minimal React UIs (student, teacher, admin): login, logout, "logged in as" (teacher and student UI: APIs through the gateway on the same origin, refresh token in sessionStorage, other roles refused; one code base copied, role settings in `portal.ts`, decision 026; student pages: timetable, courses, programme, profile, planned, decision 035) | web              |
| P5  | PostgreSQL in its own container, one database per service                                                                                                                                                                                                                                                                                              | postgres         |
| P6  | Study programmes (5 bachelor, 5 master) with full curricula: subjects with ECTS per semester number, calendar semesters, courses (a subject in a semester with one teacher) (planned, decision 031)                                                                                                                                                    |
| P7  | Enrolment: a student has a programme enrolment (programme + semester number); an admin enrols them only in courses of their programme and current semester number (planned, decision 031)                                                                                                                                                              |

**Stage 3+ (planned)**

| ID  | Feature                                                                                                                                                                                                                      | Service                       |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| L1  | Rotating signed QR code per class session (HMAC, 10 s); roster copied at open; student check-in (decision 038); the teacher sees who is present and missing, teachers read only their own sessions' check-ins (decision 041) | attendance-service (critical) |
| L2  | Sensor events (smoke, temperature, motion) over MQTT; alarms                                                                                                                                                                 | alarm-service (critical)      |
| L3  | Timetable generation (constraint solver), deferred to green windows                                                                                                                                                          | scheduling-service            |
| L4  | Attendance anomaly detection, nightly / green window                                                                                                                                                                         | anomaly-service               |
| L5  | Notifications: urgent now, digests batched                                                                                                                                                                                   | notification-service          |

## 5. Non-functional requirements

| ID  | Category       | Requirement                                                                                                                                                                                                                                                                                                                                                    |
| --- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | Sustainability | Carbon-aware workloads run in the best-scoring region at least 90% of the time when the gap is above the threshold. Measured in Grafana over 24 h: of the time when the best region's `region_score` is lower than the current region's by at least `MIN_SCORE_GAP`, the share where `scheduler_workload_region` is the region with the lowest `region_score`. |
| N2  | Sustainability | Every workload has an estimated gCO2/h visible in Grafana.                                                                                                                                                                                                                                                                                                     |
| N3  | Availability   | A region move causes **zero downtime** (rolling update, `maxUnavailable: 0`). Check: poll `/health` of a moved service during a move; 0 failed requests.                                                                                                                                                                                                       |
| N4  | Availability   | Critical services (attendance, alarm) are never scaled to zero or fully moved for carbon reasons: a pinned anchor Deployment keeps one replica in its region (decision 037).                                                                                                                                                                                   |
| N5  | Stability      | No more than one move per `MIN_STAY_SECONDS` (10 min; 60 s in demo mode).                                                                                                                                                                                                                                                                                      |
| N6  | Responsiveness | Scheduler decides on a new best region within 60 s (the move itself still obeys N5).                                                                                                                                                                                                                                                                           |
| N7  | Freshness      | Grid data polled every 15 min; data age exposed; cached fallback on failures.                                                                                                                                                                                                                                                                                  |
| N8  | Resilience     | If the carbon-service is down, the scheduler keeps the current placement (no blind moves).                                                                                                                                                                                                                                                                     |
| N9  | Delivery       | A merge to main is deployed to the local cluster within 15 min without manual steps (runner online; planned, needs CD, roadmap step 11).                                                                                                                                                                                                                       |
| N10 | Quality        | Vital-path tests run in CI; a failing test blocks the merge.                                                                                                                                                                                                                                                                                                   |
| N11 | Observability  | Every service exposes `/health` and Prometheus `/metrics` (web UIs: `/health` only, decision 022).                                                                                                                                                                                                                                                             |
| N12 | Portability    | Runs fully locally on one PC with 16 GB RAM (Docker Desktop + k3d). No paid services.                                                                                                                                                                                                                                                                          |
| N13 | Security       | No secrets in the repo; scheduler RBAC limited to get/list/patch Deployments.                                                                                                                                                                                                                                                                                  |
| N14 | Licensing      | Energy-Charts attribution (CC BY 4.0) shown in docs and dashboard.                                                                                                                                                                                                                                                                                             |
| N15 | Security       | RS256 JWT: access token 15 min, refresh token 7 days (stored hashed, rotated on use); passwords hashed with argon2id; each portal service checks the token itself: 401 = missing or bad token, 403 = wrong role or another student's data (decisions 019, 024, 036).                                                                                           |
| N16 | Security       | One entry point for the portal APIs: only listed routes under `/api/<service>` are reachable from outside; HTTPS at the edge (`http://` is redirected to `https://`); logins limited per host (5 at once, then 10 per minute), then `429` (decision 025).                                                                                                      |

## 6. Constraints

- Team of 2, effort split by microservice.
- Data source rate limit: about 2 requests/min per endpoint.
- Local machine only: no real multi-region hardware → energy accounting is
  estimated per region ([decision 008](decisions/008-energy-estimation-not-kepler.md)).

## 7. Related documents

- [Use cases](use-cases.md)
- [Architecture decisions](decisions/README.md)
- Diagrams, rendered: [diagrams page](diagrams/README.md). Sources: use cases ([platform](diagrams/use-case-platform.puml), [portal](diagrams/use-case-portal.puml)), components ([portal](diagrams/component-portal.puml), [platform](diagrams/component-platform.puml)), [deployment](diagrams/deployment.puml),
  [region move](diagrams/seq-region-move.puml), [CI/CD](diagrams/seq-ci-cd.puml),
  [API fallback](diagrams/seq-api-fallback.puml), [login](diagrams/seq-login.puml)

Data: Energy-Charts.info (Fraunhofer ISE); prices: Bundesnetzagentur | SMARD.de; CC BY 4.0.
