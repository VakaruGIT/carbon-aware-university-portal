# Architecturally Significant Use Cases

Use cases that shape the architecture. Each one forces a structural decision
(linked). Diagrams: [platform](diagrams/png/use-case-platform.png) and
[portal](diagrams/png/use-case-portal.png) use cases; all rendered diagrams are on the
[diagrams page](diagrams/README.md).

Actors: **Operator** (runs the platform, presents the demo), **Developer** (pushes
code), **Teacher**, **Timer** (the 60 s scheduler loop and nightly jobs: it starts the use cases
that run without a person), **Grid data API** (Energy-Charts), **Kubernetes**. Later: Student,
Admin, Sensor. UC1–UC4, UC6 and UC12 exist; UC5 is CI only (CD is roadmap step 11); UC7–UC11 and
UC13 are planned.

---

## Why these use cases

A use case is listed here when it forces a structural choice that is expensive to change
later:

- **UC1–UC3:** where workloads run and what happens when the data source fails (placement,
  anti-flapping, fail-safe). UC2 is the same flow as UC1 with the price signal, kept to show
  that the score is not carbon-only.
- **UC4–UC6:** how the platform is demonstrated, delivered and observed.
- **UC12:** how services trust each other (the pattern every later service reuses).
- **UC13 (planned):** how a rule that spans data of several kinds (programme, semester number, course)
  stays inside one service, and how two services keep a copied value (the teacher) consistent.
- **UC7–UC11 (planned):** each one adds a rule the platform must already support: critical
  services never move away (UC7, UC8; anchor Deployment, decision 037), deferrable work waits for green windows (UC9, UC10),
  graceful degradation (UC11).

Numbering follows the order in which the use cases were written, not their importance:
UC12 was added after UC7–UC11 were planned.

## Traceability

| Use case | Features   | Non-functional      | Decisions                    | Diagram                                               |
| -------- | ---------- | ------------------- | ---------------------------- | ----------------------------------------------------- |
| UC1      | F1–F4      | N1, N3, N5, N6, N13 | 003, 006, 011                | [region move](diagrams/png/seq-region-move.png)       |
| UC2      | F2–F4      | N1                  | 006                          | [region move](diagrams/png/seq-region-move.png)       |
| UC3      | F6         | N7, N8              | 005                          | [API fallback](diagrams/png/seq-api-fallback.png)     |
| UC4      | F5         | N5                  | 005, 016                     | [components 2/2](diagrams/png/component-platform.png) |
| UC5      | F9, F10    | N9, N10             | 004, 009                     | [CI/CD](diagrams/png/seq-ci-cd.png)                   |
| UC6      | F7, F8     | N2, N11             | 008, 014                     | [components 2/2](diagrams/png/component-platform.png) |
| UC7      | L1         | N4                  | 024, 036, 037, 038           | [check-in](diagrams/png/seq-check-in.png)             |
| UC8      | L2         | N4                  | 007, 010                     | [use cases 2/2](diagrams/png/use-case-portal.png)     |
| UC9      | L3         | N1                  | 010, 011                     | [use cases 2/2](diagrams/png/use-case-portal.png)     |
| UC10     | L4         | N1                  | 010, 012                     | [use cases 2/2](diagrams/png/use-case-portal.png)     |
| UC11     | F3, F4     | N1, N4              | 006, 011                     | [use cases 1/2](diagrams/png/use-case-platform.png)   |
| UC12     | P1, P3, P4 | N15                 | 012, 013, 019, 021, 022, 024 | [login](diagrams/png/seq-login.png)                   |
| UC13     | P6, P7, P3 | N15                 | 024, 031, 032                | [enrolment](diagrams/png/seq-enrolment.png)           |

---

## UC1 — Carbon rises in the current region, workloads move

- **Realizes:** F1, F2, F3, F4 ([spec](spec.md)).
- **Trigger:** the 60 s scheduler loop (Timer) finds that the current region's score is worse than another
  region's by at least the minimum gap.
- **Flow:**
  1. carbon-service polls Energy-Charts, computes gCO2/kWh and price per region,
     recalculates scores.
  2. region-scheduler (every 60 s) reads `/regions`, finds a better region.
  3. Anti-flapping check: gap ≥ 0.15 and last move older than `MIN_STAY_SECONDS`.
  4. Scheduler patches `nodeAffinity` of every `carbon-aware=true` Deployment.
  5. Kubernetes rolls pods onto the new region's node; old pods stop only after new
     ones are ready.
  6. Metrics: `scheduler_moves_total` increments, dashboard shows the move.
- **Quality attributes:** sustainability (N1), zero downtime (N3), stability (N5), security
  (N13: the scheduler's RBAC role allows only get/list/patch on Deployments).
- **Decisions:** [003](decisions/003-k3d-regions-as-node-labels.md),
  [006](decisions/006-region-score-anti-flapping.md),
  [011](decisions/011-plain-scheduler-loop.md).
- **Sequence:** [seq-region-move.puml](diagrams/seq-region-move.puml)

## UC2 — Electricity price spike causes a move

- **Realizes:** F2, F3, F4 ([spec](spec.md)).
- Same flow as UC1, but the change comes from the price signal (30% weight). The use-case
  diagram draws UC1 and UC2 as the two specializations of the abstract use case "Move workloads to
  the best region".
- Shows the combined score is not carbon-only.
- **Decision:** [006](decisions/006-region-score-anti-flapping.md).

## UC3 — Grid data API fails, platform keeps working

- **Realizes:** F6 ([spec](spec.md)).
- **Trigger:** Energy-Charts returns an error, times out, or HTTP 429.
- **Flow:**
  1. carbon-service keeps the last good value per region, marks `source=cache`.
  2. `region_data_age_seconds` keeps growing; dashboard shows stale data.
  3. Scheduler keeps working on cached scores. If carbon-service itself is
     unreachable, the scheduler makes **no move**.
  4. Next successful poll restores `source=live`.
- **Quality attributes:** resilience (N7, N8).
- **Decision:** [005](decisions/005-energy-charts-data-source.md).
- **Sequence:** [seq-api-fallback.puml](diagrams/seq-api-fallback.puml)

## UC4 — Demo override during the presentation

- **Realizes:** F5 ([spec](spec.md)).
- **Trigger:** operator presses a scenario button on the showcase page
  (`http://demo.localhost:8080`), or runs `POST /override` on carbon-service.
- **Flow:** carbon-service returns forced values (south = clean and cheap, others
  dirty); scheduler (demo mode, 60 s minimum stay) moves workloads within about a
  minute; the page shows the move on the map and in the history; "Back to live" clears
  the override.
- **Why significant:** live grid data changes slowly (15 min resolution, 2 h lag), so
  the presentation needs a controllable trigger without changing any code path except
  the data input.
- **Decisions:** [005](decisions/005-energy-charts-data-source.md),
  [016](decisions/016-showcase-ui.md).

## UC5 — Developer merges to main, change is deployed automatically (CI done, CD planned)

- **Realizes:** F9, F10 ([spec](spec.md)).
- **Flow:**
  1. Developer opens a PR → CI runs ruff + pytest + Docker build.
  2. PR squash-merged to main (one commit, decision 033) → CI repeats and pushes images
     `ghcr.io/dumitrulunic/<service>:<sha>` to GHCR.
  3. CD workflow on the self-hosted runner runs `helm upgrade --install` with the
     new tag and waits for the rollout.
  4. The region chosen by the scheduler is kept (charts do not set affinity).
- **Quality attributes:** delivery (N9), quality (N10).
- **Decisions:** [004](decisions/004-helm.md), [009](decisions/009-ci-cd-github-actions.md).
- **Sequence:** [seq-ci-cd.puml](diagrams/seq-ci-cd.puml)

## UC6 — Operator monitors carbon, cost and placement

- **Realizes:** F7, F8 ([spec](spec.md)).
- Grafana dashboard shows: carbon and price per region, scores, data age and source,
  current region per workload, move timeline, estimated W and gCO2/h per workload.
- **Quality attributes:** observability (N2, N11).
- **Decision:** [008](decisions/008-energy-estimation-not-kepler.md).

## UC12 — Teacher logs in and creates a class (implemented)

- **Realizes:** P1, P3, P4 (P2, P5 behind it) ([spec](spec.md)).
- **Actor:** teacher. An admin may create classes the same way (writes need the role teacher or
  admin, decision 024).
- **Trigger:** a teacher signs in and adds a weekly class.
- **Flow:**
  1. The teacher signs in in the teacher UI. It calls `POST /login` on auth-service, which
     returns an RS256 access token (15 min) and a refresh token (7 days).
  2. A client calls `POST /classes` on schedule-service with an access token. Today this client is
     the Swagger UI (`/docs`) of schedule-service, reached by port-forward. teacher-ui keeps its token
     in memory and does not show it, so the token for Swagger comes from `POST /login` in the
     Swagger UI of auth-service (decision 024). The class pages of the teacher UI come later.
  3. schedule-service checks the token itself with the cached public key of auth-service (no
     call per request) and requires the role teacher or admin.
  4. schedule-service forwards the same token to people-service (`GET /teachers/{id}`), which
     checks it too, to confirm that the teacher exists. Then schedule-service saves the class
     in its own database.
  5. When the access token expires, the client uses `POST /refresh`.
- **Failure paths:** no or bad token → `401`; wrong role (student) → `403`; public key not cached
  and auth-service unreachable → `503`; teacher not found in people-service → `422`; room not
  found → `422`; people-service or the database unreachable → `503`.
- **Why significant:** it fixes how services trust each other (stateless token check, no
  shared database, no call to auth-service per request) and how a service reads another
  service's data (HTTP, caller's token forwarded). Every later service reuses this pattern.
- **Quality attributes:** security (N15), availability (auth-service down does not stop
  token checks while the key is cached).
- **Decisions:** [012](decisions/012-http-rest-between-services.md),
  [013](decisions/013-postgres-one-instance-db-per-service.md),
  [019](decisions/019-auth-service-jwt.md), [021](decisions/021-class-service.md),
  [022](decisions/022-teacher-ui.md), [024](decisions/024-shared-jwt-check.md).
- **Sequence:** [seq-login.puml](diagrams/seq-login.puml)

---

## UC13 — Admin enrols a student in a course of their programme (planned)

- **Realizes:** P6, P7 (P3 behind it) ([spec](spec.md)).
- **Actor:** admin. Later also the course's teacher (not in this step).
- **Trigger:** a student must attend a course in the current semester.
- **Flow:**
  1. The admin calls `POST /api/curriculum/course-enrolments` with the student's id and a course id.
  2. curriculum-service checks the token (role admin) and, in its own database, that the student
     has a programme enrolment, that the course's subject belongs to the student's programme, and that
     the subject is in the student's current semester number.
  3. It saves the course enrolment. The course's weekly classes in schedule-service now belong to the
     student's week.
- **Failure paths:** no programme enrolment, other programme, other semester number → `422`; already enrolled →
  `409`; not an admin → `403`; no token → `401`.
- **Why significant:** the rule needs programme, subject, semester number and course together. Keeping
  all of them in one service (decision 031) makes it one local check instead of calls to three
  services. It also fixes how schedule-service keeps a copied teacher correct (decision 032).
- **Quality attributes:** security (N15), consistency of copied data between services.
- **Decisions:** [024](decisions/024-shared-jwt-check.md),
  [031](decisions/031-curriculum-service.md), [032](decisions/032-schedule-on-courses.md).
- **Sequence:** [seq-enrolment.puml](diagrams/seq-enrolment.puml)

---

## Planned (later stages)

These services do not exist yet. They are listed here because each one forces an
architectural rule that the platform already has to support.

## UC7 — Student scans the rotating QR code at class start (implemented, live test open)

- **Realizes:** L1 ([spec](spec.md)).
- **Trigger:** class starts; the teacher opens a session and shows the QR code; students scan it.
- **Flow:** attendance-service checks that the caller teaches the class (schedule-service) and
  copies the course's roster (curriculum-service) into its own database. It shows a code that
  changes every 10 s: an HMAC over the session id and the time window. The QR holds a link to the
  student portal (decision 040), so the phone camera opens it; the page sends the code with the
  login token; the teacher's screen lists who is present and who is missing (decision 041); the service checks the code before touching the database, then
  the session, the roster and duplicates, and stores the check-in. No other service is asked during
  check-in.
- **Why significant:** many students check in within the same minute (peak load), and the service
  must not be unavailable then. It is **critical**: it keeps at least one replica and is never
  scaled down or moved away completely for carbon (CLAUDE.md rule 4, N4). This forces the anchor
  Deployment pattern (decision 037), and forces the check-in path to depend on no non-critical
  service (roster copied at open, decision 038).
- **Quality attributes:** availability (N4), security (signed codes that live about 20 s, a
  student checks in only as themselves).
- **Decisions:** [037](decisions/037-critical-anchor-deployment.md),
  [038](decisions/038-attendance-service.md), [041](decisions/041-check-in-names-and-teacher-scope.md),
  [036](decisions/036-students-read-own-data.md),
  [024](decisions/024-shared-jwt-check.md).

## UC8 — Smoke sensor crosses a threshold, alarm goes out (planned)

- **Realizes:** L2 ([spec](spec.md)).
- **Trigger:** a sensor sends a smoke, temperature or motion event over MQTT.
- **Flow:** alarm-service receives the event, compares it with the threshold, raises an
  alarm and notifies the people in the building.
- **Why significant:** it is safety-critical and event-driven, not request-driven. It must
  ignore carbon and price completely and keep running when the grid is dirty. It brings
  a new protocol (MQTT) and RabbitMQ.
- **Quality attributes:** availability and low latency (N4).
- **Open:** the MQTT broker is not chosen yet; its decision file comes with the alarm-service
  step (CLAUDE.md rule 1).
- **Decisions:** [010](decisions/010-rabbitmq-not-kafka.md),
  [007](decisions/007-stateless-moves-stateful-home.md).

## UC9 — Admin requests next semester's timetable (planned)

- **Realizes:** L3 ([spec](spec.md)).
- **Trigger:** admin asks for a timetable with a deadline.
- **Flow:** scheduling-service puts the job in a queue; a worker starts it in a green window
  (low carbon) and is forced to run near the deadline; the result is stored and the admin is
  notified.
- **Why significant:** it is heavy compute that can wait. It needs a queue, a deadline rule
  and carbon-aware timing instead of immediate start.
- **Quality attributes:** sustainability (N1), responsiveness (deadline).
- **Decisions:** [010](decisions/010-rabbitmq-not-kafka.md),
  [011](decisions/011-plain-scheduler-loop.md).

## UC10 — Nightly attendance anomaly scan (planned)

- **Realizes:** L4 ([spec](spec.md)).
- **Trigger:** every night, or when a green window opens.
- **Flow:** anomaly-service reads attendance through the attendance-service API (never its
  database), looks for unusual patterns and stores findings for the teacher.
- **Why significant:** deferrable batch work. Workers scale with the carbon signal (KEDA and
  RabbitMQ), and the service owns its own data (CLAUDE.md rule 2).
- **Quality attributes:** sustainability (N1).
- **Decisions:** [010](decisions/010-rabbitmq-not-kafka.md),
  [012](decisions/012-http-rest-between-services.md).

## UC11 — Carbon is high everywhere, non-critical services scale down (planned)

- **Realizes:** F3, F4 (extended to scale-down) ([spec](spec.md)).
- **Trigger:** all three regions have a score above a limit.
- **Flow:** the scheduler keeps critical services as they are, reduces replicas of
  non-critical ones to their minimum, and restores them when the score falls.
- **Why significant:** it defines graceful degradation by service criticality, which
  is the rule that protects attendance and alarm.
- **Quality attributes:** sustainability (N1), availability (N4).
- **Decisions:** [006](decisions/006-region-score-anti-flapping.md),
  [011](decisions/011-plain-scheduler-loop.md).
