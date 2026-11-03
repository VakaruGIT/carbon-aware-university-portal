# TODO

Task list per person. Order and status of steps: [docs/roadmap.md](docs/roadmap.md).
Rules: [CLAUDE.md](CLAUDE.md) — one small step at a time, docs first, one branch per
feature, never push to `main`.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done

---

## Shared (both)

- [ ] Install local tools: Docker Desktop, k3d, Helm, kubectl, uv, Node (for UIs + prettier)
- [x] Agree on shared API conventions (error format, IDs, timestamps, pagination) — [decision 017](docs/decisions/017-api-conventions.md), accepted
- [ ] Prepare presentation: 5 min use-case walkthrough, live demo script

---

## Andrei

### Stage 1 — platform

- [x] Monitoring stack — kube-prometheus-stack values, scraping (roadmap 8)
- [x] Carbon dashboard — recording rules (W, gCO2) + Grafana dashboard (roadmap 9)

### Stage 2 — portal services

Minimal MVP: students, teachers, classes, rooms stored in the database. No attendance yet.

- [x] **PostgreSQL** (home region, Helm chart, not carbon-aware)
  - [x] confirm [decision 013](docs/decisions/013-postgres-one-instance-db-per-service.md): separate Postgres container, one database per service
  - [x] persistent volume on the platform node
- [x] **people-service** — students and teachers
  - [x] tables: `students` (id, name, email, group), `teachers` (id, name, email, department)
  - [x] REST API: create / list / get / update / delete
  - [x] migrations (Alembic), small seed data for the demo
  - [x] vital tests: create + read, unique email
  - [x] chart (carbon-aware, migration hook Job), CI, live test: region move west → south with 0 of 1433 requests failed, database outage → `503` without restarts
- [x] **class-service** — classes and rooms
  - [x] tables: `rooms` (id, name, building, capacity, created_at, updated_at), `classes` (id, name, teacher_id, room_id, weekday, start_time, end_time, created_at, updated_at)
  - [x] `teacher_id` checked against people-service on create / change ([decision 021](docs/decisions/021-class-service.md))
  - [x] REST API: create / list / get / update / delete
  - [x] vital tests: create + read, capacity > 0, end after start, unknown teacher → 422, people-service down → 503, room in use → 409, migrations, seed
  - [x] chart (carbon-aware, migration hook Job), CI, live test: region move south → west with 0 of 1421 requests failed, people-service outage → `503` on writes only, database outage → `/ready` `503` without restarts
- [x] **CI for UIs** (roadmap 18a, before the Teacher UI code) — [decision 023](docs/decisions/023-ci-node-uis.md) (supersedes the service discovery of 020)
  - [x] `ci.yml`: `changes` outputs `python`, `node`, `services`; new `node (<ui>)` job; `image` builds both kinds
  - [x] try the `changes` job's shell step locally on folders with `package.json` / `pyproject.toml`; update `.github/workflows/README.md`
- [x] **Teacher UI** (React) — minimal: login, logout, "logged in as …" page ([decision 022](docs/decisions/022-teacher-ui.md))
  - [x] app: login, refresh on reload, logout, wrong role refused; Vitest tests
  - [x] image (node build → nginx, `/api/auth` proxy, `/health`), chart + Ingress `teacher.localhost`, chart tests
  - [x] live test: teacher login works, student refused, region move with 0 failed requests
- [x] **Shared JWT check** (roadmap 21) — `auth.py` in people-service and class-service ([decision 024](docs/decisions/024-shared-jwt-check.md))
  - [x] docs approved: decision 024, spec, both READMEs
  - [x] people-service: `auth.py`, role rules on routes, Swagger bearer scheme, tests, chart `AUTH_SERVICE_URL`
  - [x] class-service: same, forwards the token to people-service, seed logs in as admin, tests, chart
  - [~] live test: passed (16 checks: no token → 401, student write → 403, teacher write → 201, token forwarded, unknown teacher → 422); auth-service down: pods with a cached key keep working, a new pod answers `503` and recovers when auth-service is back; region move south ↔ west with 0 of 5537 failed requests (including class PATCH with the forwarded token)

---

## Dima

### Stage 1 — platform

- [x] Local cluster — k3d config (platform node + 3 region nodes), Makefile (roadmap 2)
- [x] carbon-service — live carbon + price per region, scores, override (roadmap 3–4)
- [x] demo — dummy carbon-aware service + chart (roadmap 5)
- [x] region-scheduler — move decision, nodeAffinity patch, RBAC, chart (roadmap 6–7)
  - [x] service, tests, Dockerfile, CI, chart + RBAC; first live move central → west
  - [x] demo scenario test: deploy with `values-demo.yaml` (60 s stay), start a curl loop,
        `POST /override` on carbon-service (south clean) → demo moves to south with 0 failed
        requests → `DELETE /override` → back to live data (passed: west → south, 0 of 422
        requests failed)
- [x] CI — GitHub Actions: lint, tests, build, push to GHCR (roadmap 10)
- [ ] CD — self-hosted runner + deploy workflow (roadmap 11)
- [x] Showcase page in demo — map, scenario buttons, history (roadmap 12, decision 016)

### Stage 2 — portal services

- [x] **auth-service** — login + role-based access
  - [x] decision file: JWT (access + refresh), roles `student`, `teacher`, `admin`
  - [x] table: `users` (id, email, password_hash, role, person_id → people-service id)
  - [x] endpoints: login, refresh, me, admin creates users / assigns roles
  - [x] password hashing (argon2/bcrypt), token signing key from a k8s Secret
  - [x] shared JWT check for other services (verify signature + role) — Andrei does it in roadmap step 21 (people-service and class-service, [decision 024](docs/decisions/024-shared-jwt-check.md))
  - [x] vital tests: wrong password rejected, expired token rejected, role checks
- [x] CI: tests run only on the affected service ([decision 020](docs/decisions/020-ci-affected-services-only.md))
- [x] **Ingress / gateway** — one entry point, routes `/api/<service>`, TLS at the edge ([decision 025](docs/decisions/025-gateway.md))
  - [x] docs approved: decision 025, spec, roadmap, k3d README
  - [x] chart `deploy/helm/gateway/`: Ingress allow-list, middlewares (strip prefix, redirect, login rate limit, headers, body size), README; `make up` installs it before the services
  - [x] teacher-ui: nginx proxy removed (`/api/` → 404), HTTPS-only Ingress, README
  - [x] chart tests: only listed routes, prefix stripped, no `/metrics` `/docs` `/health` outside, login limited, redirect on every UI host
  - [x] diagrams: gateway in `deployment.puml`, `component-portal.puml`, `seq-login.puml`
  - [x] live test (Windows 11, 2026-11-02): `http://` → `301`/`308` to `https://…:8443` (Traefik default cert); admin login, `/me`, students, rooms through the gateway; no token → `401`; `/metrics`, `/docs`, `/health`, JWKS, `/users`, `/openapi.json` → `404`; 70 KB body → `413`; quick logins: 5 pass, then `429`; region move west → south with 0 of 2703 requests failed
- [x] **Student UI** (React) — minimal: login, logout, "logged in as …" page ([decision 026](docs/decisions/026-student-ui.md))
  - [x] docs approved: decision 026, spec, roadmap
  - [x] teacher-ui: role settings moved to `src/portal.ts` (no behaviour change)
  - [x] student-ui: copy with its own `portal.ts`, README, Vitest tests
  - [x] chart `deploy/helm/student-ui/`, `student.localhost` in the gateway hosts, Makefile `SERVICES`
  - [x] chart tests: `test_web_uis.py` over both UIs, copies stay identical except `portal.ts`
  - [x] live test (Windows 11, 2026-11-03): `http://` → `301` to `https://student.localhost:8443`; bundle carries "This portal is for students."; student account logs in and `/me` works through the gateway; `/api/x`, `/api/people/metrics` → `404`; region move central/south → west with 0 of 2973 requests failed. Refusing a teacher, reload and logout are covered by Vitest (same code as teacher-ui), not clicked in a browser
- [x] **Seed data** — `make seed`: many test users of every role ([decision 027](docs/decisions/027-make-seed.md))
  - [x] docs approved: decision 027, roadmap
  - [x] seed script (standard library): generated people, rooms, classes, logins; idempotent; vital tests
  - [x] chart `deploy/helm/seed/` (Job + ConfigMap), Secret `seed-users`, `make seed`, `make passwords`, README
  - [x] live test (Windows 11, 2026-11-03): 300 students, 30 teachers, 20 rooms, 60 classes, 333 logins in 38 s; second run adds nothing; a seed student, teacher and admin log in through the gateway; no auth-service restart
- [x] **Rename class-service → schedule-service** ([decision 029](docs/decisions/029-schedule-service.md))
  - [x] docs approved: decisions 029, 030, roadmap
  - [x] folder, chart, image, database `schedule`, Secret, gateway `/api/schedule`, Makefile, CI, metrics
  - [x] tests, READMEs, spec, use cases, diagrams
  - [~] live test (Windows 11, 2026-11-03): fresh cluster, schedule-service 2/2 ready, `/api/schedule/rooms` and `/classes` answer through the gateway, old `/api/class` → `404`, no `class-service` left; region move not seen (fresh cluster, 10 min minimum stay), to repeat
- [x] **One seed** ([decision 030](docs/decisions/030-one-seed.md))
  - [x] people-service and schedule-service: demo seeds removed
  - [x] `make seed`: unique names, `@example.com`, first admin `admin@example.com` gets `SEED_PASSWORD`
  - [x] unit tests and UI tests use `@example.com`
  - [x] live test (Windows 11, 2026-11-03): fresh cluster, `make seed SEED_PASSWORD=adminadmin`: 300 / 30 / 20 / 60 / 333 added, first admin updated, 0 failed; first admin, seed admin, student and teacher log in with `adminadmin`; no `@example.org` rows; names unique
- [ ] **Admin UI** (React) — minimal: login, logout, "logged in as …" page

---

## Later (not assigned yet)

- [ ] attendance-service — rotating signed QR check-in (**critical**) + attendance pages in the UIs
- [ ] Richer UIs — manage students, teachers, classes, rooms from the Admin / Teacher UI
- [ ] RabbitMQ (decision 010) — first async messaging
- [ ] alarm-service — sensor events over MQTT (**critical**)
- [ ] scheduling-service — timetable solver, runs in green windows
- [ ] anomaly-service — attendance anomaly detection, nightly / green window
- [ ] notification-service — urgent now, digests batched
- [ ] Logs + traces — Loki, Tempo / OpenTelemetry
- [ ] KEDA — carbon-aware scaling of queue workers
