# Roadmap — big goal, small steps

## Big goal

A carbon-aware university portal on Kubernetes: workloads automatically run in the
region with the cleanest and cheapest electricity, with CI/CD, monitoring and carbon
metrics, and portal microservices (classes, QR attendance, alarms, scheduling,
anomaly detection) on top.

## How we work

See **Rule 0** in [CLAUDE.md](../CLAUDE.md): one small step at a time per person, docs
before code, user approval before the next step. Andrei and Dima work in parallel, each
on their own step. Status: `todo` → `docs` (docs written, waiting
for approval) → `approved` → `in progress` → `done`.

## Stage 1 — MVP platform

| #   | Step                   | Output                                                                                                                                                 | Status |
| --- | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------ |
| 1   | Project documentation  | CLAUDE.md, spec, use cases, decisions, diagrams, roadmap, repo config files                                                                            | done   |
| 2   | Local cluster          | `deploy/k3d/cluster.yaml` (1 platform node + 3 region nodes), Makefile `cluster-up/down/status`. Docs: [deploy/k3d/README.md](../deploy/k3d/README.md) | done   |
| 3   | carbon-service         | service + vital tests + Dockerfile + README                                                                                                            | done   |
| 4   | carbon-service chart   | Helm chart, runs on platform node                                                                                                                      | done   |
| 5   | demo                   | service + Dockerfile + chart (`carbon-aware: "true"`)                                                                                                  | done   |
| 6   | region-scheduler       | service + vital tests + Dockerfile + README                                                                                                            | done   |
| 7   | region-scheduler chart | Helm chart + RBAC (get/list/patch Deployments)                                                                                                         | done   |
| 8   | Monitoring             | kube-prometheus-stack values, scrape configs                                                                                                           | done   |
| 9   | Carbon dashboard       | recording rules (energy, gCO2) + Grafana dashboard                                                                                                     | done   |
| 10  | CI                     | `.github/workflows/ci.yml`: lint, tests, build, push to GHCR                                                                                           | done   |
| 11  | CD                     | self-hosted runner setup doc + `.github/workflows/cd.yml` (Andrei), decision 044                                                                       | done   |
| 12  | Demo                   | showcase page in demo (map, scenarios, history; decision 016), demo script                                                                             | done   |

## Stage 2 — minimal portal (steps 13–30)

| #   | Step                        | Notes                                                                                                                                              | Status |
| --- | --------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| 13  | PostgreSQL                  | separate container, one database per service (Andrei)                                                                                              | done   |
| 14  | auth-service                | JWT, roles student/teacher/admin (Dima), decision 019                                                                                              | done   |
| 15  | people-service              | students, teachers (Andrei)                                                                                                                        | done   |
| 16  | Ingress / gateway           | single HTTPS entry point (Dima), decision 025                                                                                                      | done   |
| 17  | class-service               | classes, rooms (Andrei), decision 021                                                                                                              | done   |
| 18a | CI for UIs                  | test and build folders with a `package.json` (Andrei), decision 023                                                                                | done   |
| 18  | Teacher UI                  | minimal: login, logout (Andrei), decision 022                                                                                                      | done   |
| 19  | Student UI                  | minimal: login, logout (Dima), decision 026                                                                                                        | done   |
| 20  | Admin UI                    | login, logout, Users page (list, create, change, delete); `/api/auth/users` on the admin host only (Andrei), decisions 043, 046                    | done   |
| 21  | Shared JWT check            | `auth.py` in people-service and class-service (Andrei), decision 024                                                                               | done   |
| 22  | Seed data                   | `make seed`: 300 students, 30 teachers, logins for all (Dima), decision 027                                                                        | done   |
| 23  | schedule-service            | rename of class-service, no behaviour change (Dima), decision 029                                                                                  | done   |
| 24  | One seed                    | `make seed` only: service demo seeds removed, unique names, `@example.com` (Dima), decision 030                                                    | done   |
| 25  | curriculum-service          | programmes, subjects (ECTS), semesters, courses, programme enrolments, admin course enrolment (Dima), decision 031                                 | done   |
| 26  | schedule-service on courses | class → course, teacher copied, no room/teacher overlap, old classes deleted (Dima), decision 032                                                  | done   |
| 27  | Seed: academic data         | `make seed`: 10 programmes, 300 subjects, 60 courses, 300 programme enrolments, 1 800 course enrolments, 120 sessions (Dima), decisions 030–032    | done   |
| 28  | Design system               | RMO name, logo, burgundy/plum tokens, Tailwind v4 + shadcn/ui in teacher-ui and student-ui; Login and "logged in as" restyled (Dima), decision 034 | done   |
| 29  | Student pages               | timetable, courses, programme, profile in student-ui; combined reads in curriculum, schedule, people (Dima), decision 035                          | done   |
| 30  | Students read own data      | own record, enrolments and overview only, in people and curriculum; teachers, catalogue, classes open (Andrei), decision 036                       | done   |

## Stage 3 — critical portal services

| #   | Step                          | Notes                                                                                                                                                   | Status |
| --- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| 31  | attendance-service            | sessions, roster copy, rotating HMAC QR code, check-in rules, tests (Andrei), decisions 037, 038                                                        | done   |
| 32  | attendance-service chart      | anchor + carbon-aware Deployment, PDB, Secrets, gateway `/api/attendance` (Andrei), decision 037                                                        | done   |
| 33  | Teacher UI: attendance        | open a session, show the rotating QR, live check-in count (Andrei), decision 039                                                                        | done   |
| 34  | Student UI: check-in          | QR link, `/check-in` page (login then check-in), login kept across tabs (Andrei), decision 040                                                          | done   |
| 35  | Phone test mode               | `make phone`: sslip.io hosts, port-forward on the Wi-Fi while it runs (Andrei), decision 040                                                            | done   |
| 36  | Check-in names, teacher scope | present / missing names on the teacher screen; teachers read only their sessions' check-ins (Andrei), decision 041                                      | done   |
| 37  | AI: anomaly-service docs      | decision 042, service README, spec L4, UC10 (Andrei)                                                                                                    | done   |
| 38  | Attendance history            | attendance-service `GET /records`, `POST /history`; `make seed` adds 6 past weeks (Andrei), decision 042                                                | done   |
| 39  | anomaly-service               | scan loop, features, Isolation Forest, Groq reason with template fallback, API, vital tests (Andrei), decision 042                                      | done   |
| 40  | anomaly-service chart         | carbon-aware Deployment, database `anomaly`, Secret `groq-api`, gateway `/api/anomaly`, diagrams (Andrei), decision 042                                 | done   |
| 41  | Teacher UI: warnings          | Warnings tab: flagged students of own courses with the reason (Andrei), decision 042                                                                    | done   |
| 42  | Demo mode on the showcase     | Enter / Exit demo, Next applies a scenario and highlights it (Andrei), decision 053                                                                     | done   |
| 43  | `make demo`                   | demo settings, AI scan, logins printed, demo tabs opened; `make demo-off` (Andrei)                                                                      | done   |
| 44  | AI proof in Grafana           | AI component row: scans by trigger, carbon at the scan, flagged students, LLM vs template reasons (Andrei), decision 042                                | done   |
| 45  | Demo mode in the UIs          | Enter demo in teacher-, student- and admin-ui: shared tour, steps per UI (Andrei), decision 053                                                         | done   |
| 46  | Move classes and waves        | region-scheduler: flexible / standard / careful per chart label, at most 2 moves per round, the next wave after the last rollout (Andrei), decision 045 | done   |
| 47  | CodeCarbon in the AI scan     | anomaly-service: energy and CO2 per scan, region the scan ran in, migration 0002, Grafana panel (Andrei), decision 047                                  | done   |
| 48  | AI scan in green windows      | anomaly-service: four periods a day, a scan as soon as power is green, at the latest after 24 h (Andrei), decision 048                                  | done   |
| 49  | Tracing                       | OpenTelemetry in the 9 Python services (shared `app/tracing.py`), Tempo on the platform node, Grafana data source (Andrei), decision 049                | done   |
| 50  | Teacher UI: classes           | Classes tab: weekly classes, add a class for an own course (UC12) (Andrei)                                                                              | done   |
| 51  | Admin UI: enrolments          | Enrolments tab: a student's study, enrol in an open course (UC13) (Andrei)                                                                              | done   |
| 52  | Moves in Grafana              | moves per hour by target region, moves per Deployment in 24 h (spec F8) (Andrei)                                                                        | done   |
| 53  | Teachers write own classes    | a teacher creates and changes classes of own courses only; people, rooms and class deletes for admins (Andrei), decision 050                            | done   |
| 54  | Admin UI: people              | People tab: students and teachers listed, searched, added, changed, deleted (Andrei), decision 051                                                      | done   |
| 55  | Holidays                      | schedule-service holidays (first day + days), admin Holidays tab, student timetable, no check-in on a holiday (Andrei), decision 052                    | done   |
| 56  | Trusted local certificates    | optional mkcert: `make certs`, hint in `make up` (Dima), decision 054                                                                                   | done   |

Next: [future work](future-work.md).

Order note: step 10 (CI) was done before step 5, so every later step is checked by CI.
From step 6 on, two tracks run in parallel: Dima does 6–7, Andrei does 8–9 and 11.

Each Stage 2 step starts with its own decision file and spec update.

## Team

Two members, work split by microservice: **Andrei** (Andrei-Flavius Vacaru) and **Dima** (Dumitru
Lunic). Who does what: [TODO.md](../TODO.md).
