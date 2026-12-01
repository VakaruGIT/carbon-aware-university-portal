# TODO

Task list per person. Order and status of steps: [docs/roadmap.md](docs/roadmap.md).
Rules: [CLAUDE.md](CLAUDE.md) — one small step at a time, docs first, one branch per
feature, never push to `main`.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done. A step is done with its docs and vital tests
(CLAUDE.md rule 0); its live tests are listed under it and may still be open.

---

## Shared (both)

- [x] Install local tools: Docker Desktop, k3d, Helm, kubectl, uv, Node (for UIs + prettier)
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
  - [x] `teacher_id` checked against people-service on create / change ([decision 021](docs/decisions/021-class-service.md)); since [decision 032](docs/decisions/032-schedule-on-courses.md) the teacher comes from the course
  - [x] REST API: create / list / get / update / delete
  - [x] vital tests: create + read, capacity > 0, end after start, unknown teacher → 422, people-service down → 503, room in use → 409, migrations, seed
  - [x] chart (carbon-aware, migration hook Job), CI, live test: region move south → west with 0 of 1421 requests failed, people-service outage → `503` on writes only, database outage → `/ready` `503` without restarts
- [x] **CI for UIs** (roadmap 18a, before the Teacher UI code) — [decision 023](docs/decisions/023-ci-node-uis.md) (supersedes the service discovery of 020)
  - [x] `ci.yml`: `changes` outputs `python`, `node`, `services`; new `node (<ui>)` job; `image` builds both kinds
  - [x] try the `changes` job's shell step locally on folders with `package.json` / `pyproject.toml`; update `.github/workflows/README.md`
- [x] **Teacher UI** (React) — minimal: login, logout, "logged in as …" page ([decision 022](docs/decisions/022-teacher-ui.md))
  - [x] app: login, refresh on reload, logout, wrong role refused; Vitest tests
  - [x] image (node build → nginx, `/health`), chart + Ingress `teacher.localhost`, chart tests
  - [x] live test: teacher login works, student refused, region move with 0 failed requests
- [x] **Shared JWT check** (roadmap 21) — `auth.py` in people-service and class-service ([decision 024](docs/decisions/024-shared-jwt-check.md))
  - [x] docs approved: decision 024, spec, both READMEs
  - [x] people-service: `auth.py`, role rules on routes, Swagger bearer scheme, tests, chart `AUTH_SERVICE_URL`
  - [x] class-service: same, forwards the token to people-service, seed logs in as admin, tests, chart
  - [x] live test: passed (16 checks: no token → 401, student and teacher write → 403, admin write → 201, token forwarded, unknown teacher → 422); auth-service down: pods with a cached key keep working, a new pod answers `503` and recovers when auth-service is back; region move south ↔ west with 0 of 5537 failed requests (including class PATCH with the forwarded token)

- [x] **Students read only their own data** ([decision 036](docs/decisions/036-students-read-own-data.md), closes the decision 035 trade-off)
  - [x] docs approved: decision 036, spec P1 / N15, roadmap, people-service and curriculum-service READMEs
  - [x] people-service: `check_own_student` / `own_student_filter` in `auth.py`, `/students` routes, vital tests
  - [x] curriculum-service: same helpers, programme enrolments, course enrolments, overview, vital tests
  - [x] live test through the gateway: own data `200`, another student `403`, lists narrowed to the own rows
- [x] **attendance-service** — rotating signed QR check-in (**critical**) ([decision 037](docs/decisions/037-critical-anchor-deployment.md), [decision 038](docs/decisions/038-attendance-service.md))
  - [x] docs approved: decisions 037, 038, spec L1 / N4, UC7, service README, `activity-uc7-attendance.puml`
  - [x] service (step 31): data model + migration, sessions + roster copy, rotating code, check-in rules, `auth.py` with the 036 helpers, metrics, vital tests
  - [x] chart (step 32): anchor + carbon-aware Deployment, PDB, Secrets, database `attendance`, gateway route, chart tests
  - [x] live test (step 32): through the gateway, check-in of a seed student (2026-11-07)
  - [x] region move during check-ins: only the mobile pods move, the anchor stays, 7 of 7 check-ins accepted during the waves
  - [x] teacher-ui attendance page (step 33, [decision 039](docs/decisions/039-teacher-attendance-page.md)): Attendance tab, check-in screen with the QR, `postJson` in both UIs, Vitest (55 teacher-ui, 59 student-ui); browser check passed (2026-11-07)
  - [x] student-ui check-in page (step 34, [decision 040](docs/decisions/040-student-check-in-page.md)): QR holds a link, `/check-in` page, login kept across tabs (`keepLogin` in `portal.ts`); Vitest: student-ui 72, teacher-ui 61; live test passed (2026-11-07)
  - [x] phone test mode (step 35, decision 040): `make phone` / `make phone-off`, `extraHosts` in the gateway and UI charts, chart tests; tried on a real phone: passed
  - [x] names and teacher scope (step 36, [decision 041](docs/decisions/041-check-in-names-and-teacher-scope.md)): people-service `?id=` for students, attendance `GET /sessions/{id}/roster`, `GET /check-ins` narrowed for teachers, Present / Missing lists in teacher-ui; tests: people 54, attendance 76, teacher-ui 64; live test passed (2026-11-07)
  - [x] live test following [docs/testing-check-in.md](docs/testing-check-in.md): laptop, phone, API
- [x] **Admin UI** (roadmap 20, [decision 043](docs/decisions/043-admin-ui.md))
  - [x] docs: decision 043, admin-ui README, roadmap
  - [x] admin-ui: copy of teacher-ui, `portal.ts`, Users page, Vitest
  - [x] chart `deploy/helm/admin-ui/`, gateway `admin.localhost` + `gateway-admin` Ingress, chart tests, Makefile
  - [x] live test: admin creates a login, the new login works, change and delete; `/api/auth/users` 404 on the other hosts
- [x] **Demo mode** (roadmap 42–43, showcase page of [decision 016](docs/decisions/016-showcase-ui.md))
  - [x] docs: demo README, roadmap
  - [x] Enter / Exit demo with Next and the highlight box; `GET /api/tour`; tests
  - [x] `make demo`, `make demo-off` (`deploy/demo/demo.py`), tests
  - [ ] test it before the presentation
- [x] **CD** (roadmap 11, [decision 044](docs/decisions/044-cd-pull-and-import.md))
  - [x] docs: decision 044, runner setup in `.github/workflows/README.md`, roadmap
  - [x] `make release`, `make release-all`, `.github/workflows/cd.yml`, `deploy/tests/test_cd.py`
  - [x] register the runner on the PC with the cluster
  - [ ] live test: a merge to `main` is deployed with no manual step, within 15 min (N9)
- [x] **anomaly-service** — the AI component, UC10 / L4 ([decision 042](docs/decisions/042-anomaly-service.md))
  - [x] docs (step 37): decision 042, service README, spec L4, UC10, roadmap
  - [x] attendance history (step 38): `GET /records`, `POST /history` (off by default), `make seed` adds 6 past weeks with planted patterns
  - [x] service (step 39): scan loop, features, Isolation Forest, Groq reason with template fallback, API, vital tests
  - [x] chart (step 40): carbon-aware, database `anomaly`, Secret `groq-api`, gateway routes, diagrams
  - [x] teacher-ui Warnings tab (step 41)
  - [x] live test: `make up`, `make seed`, `POST /api/anomaly/runs`, every reason written by the LLM, a teacher reads only the warnings of own courses, a `green` scan started by the loop
- [x] **Teacher Classes tab** (roadmap 50, UC12): weekly classes, add a class for an own course; Vitest
  - [x] live test: add a class through the gateway, a busy room is refused with its reason
- [x] **Admin Enrolments tab** (roadmap 51, UC13): student, programme, open courses, enrol; Vitest
  - [x] live test: a new student in a programme, enrolled in an open course: the course and its classes are in their week
- [x] **Moves panels** (roadmap 52, spec F8): moves per hour by target region, moves per Deployment in 24 h
- [x] **Move classes and waves** (roadmap 46, [decision 045](docs/decisions/045-move-classes-and-staggered-moves.md)): region-scheduler, chart labels, vital tests
  - [x] live test: override with central clean, 60 s stay: anomaly-service and demo move first, then 2 standard services per round, auth-service and attendance-service last; the attendance anchor stays
- [x] **CodeCarbon** (roadmap 47, [decision 047](docs/decisions/047-codecarbon-for-the-ai-scan.md)): energy and CO2 per scan, migration 0002, Grafana panel, vital tests
- [x] **AI scan in green windows** (roadmap 48, [decision 048](docs/decisions/048-scan-in-green-windows.md)): 6 h periods, 24 h deadline, vital tests
- [x] **Tracing** (roadmap 49, [decision 049](docs/decisions/049-opentelemetry-tracing-tempo.md)): `app/tracing.py` in 9 services, Tempo, Grafana data source, tests
  - [x] live test: `make monitoring-up`, creating a class shows one trace across schedule-, curriculum- and auth-service in Tempo
- [x] **Teachers write only their own classes** (roadmap 53, [decision 050](docs/decisions/050-teachers-write-own-classes.md)): schedule-service owner check, rooms and class deletes for admins, people-service writes for admins, vital tests, UC12 activity
  - [x] live test through the gateway: a teacher changes an own class (`200`), another teacher's class, a class delete, a room write and a student or teacher write give `403`
- [x] **Admin UI: People tab** (roadmap 54, [decision 051](docs/decisions/051-admin-manages-people.md)): students and teachers, search, add, edit, delete; Vitest
  - [x] live test: add a student, change their group, delete them
- [x] **Holidays** (roadmap 55, [decision 052](docs/decisions/052-holidays.md)): schedule-service `/holidays` (first day + days), admin Holidays tab, student timetable, `409 holiday` on session open, teacher-ui message; vital tests
  - [x] live test: a holiday for today, the student reads it, a teacher cannot add one, Start check-in is refused with the name; after delete the check-in opens again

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
  - [x] diagrams: gateway in `deployment.puml`, `component-portal.puml`
  - [x] live test: `http://` → `301`/`308` to `https://…:8443` (Traefik default cert); admin login, `/me`, students, rooms through the gateway; no token → `401`; `/metrics`, `/docs`, `/health`, JWKS, `/users`, `/openapi.json` → `404`; 70 KB body → `413`; quick logins: 5 pass, then `429`; region move west → south with 0 of 2703 requests failed
- [x] **Student UI** (React) — minimal: login, logout, "logged in as …" page ([decision 026](docs/decisions/026-student-ui.md))
  - [x] docs approved: decision 026, spec, roadmap
  - [x] teacher-ui: role settings moved to `src/portal.ts` (no behaviour change)
  - [x] student-ui: copy with its own `portal.ts`, README, Vitest tests
  - [x] chart `deploy/helm/student-ui/`, `student.localhost` in the gateway hosts, Makefile `SERVICES`
  - [x] chart tests: `test_web_uis.py` over both UIs, copies stay identical except `portal.ts`
  - [x] live test: `http://` → `301` to `https://student.localhost:8443`; bundle carries "This portal is for students."; student account logs in and `/me` works through the gateway; `/api/x`, `/api/people/metrics` → `404`; region move central/south → west with 0 of 2973 requests failed. Refusing a teacher, reload and logout are covered by Vitest (same code as teacher-ui), not clicked in a browser
- [x] **Seed data** — `make seed`: many test users of every role ([decision 027](docs/decisions/027-make-seed.md))
  - [x] docs approved: decision 027, roadmap
  - [x] seed script (standard library): generated people, rooms, classes, logins; idempotent; vital tests
  - [x] chart `deploy/helm/seed/` (Job + ConfigMap), Secret `seed-users`, `make seed`, `make passwords`, README
  - [x] live test: 300 students, 30 teachers, 20 rooms, 60 classes, 333 logins in 38 s; second run adds nothing; a seed student, teacher and admin log in through the gateway; no auth-service restart
- [x] **Rename class-service → schedule-service** ([decision 029](docs/decisions/029-schedule-service.md))
  - [x] docs approved: decisions 029, 030, roadmap
  - [x] folder, chart, image, database `schedule`, Secret, gateway `/api/schedule`, Makefile, CI, metrics
  - [x] tests, READMEs, spec, use cases, diagrams
  - [x] live test: fresh cluster, schedule-service 2/2 ready, `/api/schedule/rooms` and `/classes` answer through the gateway, old `/api/class` → `404`, no `class-service` left; region move with 0 failed requests (all services in waves under load)
- [x] **One seed** ([decision 030](docs/decisions/030-one-seed.md))
  - [x] people-service and schedule-service: demo seeds removed
  - [x] `make seed`: unique names, `@example.com`, first admin `admin@example.com` gets `SEED_PASSWORD`
  - [x] unit tests and UI tests use `@example.com`
  - [x] live test: fresh cluster, `make seed SEED_PASSWORD=adminadmin`: 300 / 30 / 20 / 60 / 333 added, first admin updated, 0 failed; first admin, seed admin, student and teacher log in with `adminadmin`; no `@example.org` rows; names unique
- [x] **curriculum-service** — programmes, subjects (ECTS), semesters, courses, programme and course enrolments ([decision 031](docs/decisions/031-curriculum-service.md))
  - [x] docs approved: decisions 031, 032, spec P6/P7, use case UC13, service README, diagrams
  - [x] service: data model + Alembic migration (6 tables), API for the six collections, `auth.py`, metrics
  - [x] rules: strict course enrolment (`no_programme_enrolment`, `not_in_programme`, `wrong_semester_number`, `already_enrolled`); teacher / student checked in people-service; teacher change refused while classes exist
  - [x] vital tests (rule, checks, roles, migrations): 60
  - [x] chart `deploy/helm/curriculum-service/`, database `curriculum` in postgres values and `POSTGRES_DBS`, `make up`, gateway `/api/curriculum/*`, chart tests
  - [x] live test: through the gateway, region move with 0 failed requests (all services in waves, 0 of 17 318 under load)
    - [x] live test: 2 pods `Ready`, migration Job done; `make seed`: 10 / 300 / 1 / 60 / 300 / 1 800 added, 0 failed, second run adds nothing; through the gateway a BCS student has 6 courses, a BDS course gives `422 not_in_programme`, the same course twice `409 already_enrolled`, no token `401`; `/api/curriculum/metrics`, `/health`, `/docs` not routed (`404`)
    - [x] region move with 0 failed requests
- [x] **schedule-service on courses** ([decision 032](docs/decisions/032-schedule-on-courses.md))
  - [x] docs: schedule-service README (API, data, errors, why, tests planned)
  - [x] migration: delete old classes, add `course_id`, `semester_id`, drop `name`
  - [x] create: course checked in curriculum-service, teacher and semester copied; no `teacher_id` from the client; people-service check removed
  - [x] overlap check per semester: `409 room_busy`, `409 teacher_busy`; filter `?course_id=`
  - [x] one lock per semester for class writes, so two writes at once cannot both pass the overlap check
  - [x] chart: `CURRICULUM_SERVICE_URL` / `CURRICULUM_TIMEOUT` instead of the people-service settings
  - [x] seed: the 120 sessions of step 27 come here, because the old seed can no longer create classes
  - [x] vital tests, README, gateway unchanged (`/api/schedule`)
  - [x] live test: migration deleted the 60 old classes; `make seed`: 120 classes added, 0 failed, second run adds none; through the gateway 0 room and 0 teacher clashes, all in the 3 slots; a BCS student has 12 sessions (3/3/2/2/2), no clash; same room and time → `409 room_busy`, random course → `422 unknown_course`, `teacher_id` in the body → `422`; teacher change of a course with classes → `409 course_has_classes`; `?course_id=` gives its 2 classes
- [x] **Seed: academic data** (decisions 030–032)
  - [x] 10 programmes, 300 subjects (semester-number-1 names hand-written, later ones from a pool), semester Winter 2026/27
  - [x] 60 courses (semester-number-1 subjects): teachers by department, 10 × 1 / 10 × 2 / 10 × 3, same subject → same teacher
  - [x] 300 programme enrolments (40 per BSc, 20 per MSc, semester number 1), 1 800 course enrolments
  - [x] 120 sessions (2 × 180 min per course) in 08:00–11:00, 11:30–14:30, 15:00–18:00, Mon–Fri: no clash for room, teacher or programme
  - [x] vital tests (no clashes, counts, idempotent: `deploy/tests/test_seed.py`), live test on a fresh cluster
- [x] **Design system** ([decision 034](docs/decisions/034-design-system.md), [docs/design-system.md](docs/design-system.md))
  - [x] docs: decision 034, design-system.md, logo and favicon (`docs/design/`), name RMO University in README / spec / CLAUDE.md
  - [x] Tailwind v4, shadcn/ui (Button, Input, Label, Card, Alert), Inter font, tokens, logos in teacher-ui and student-ui (identical, copy test green)
  - [x] Login and "logged in as" restyled: login card, top bar, content column
  - [x] contrast test (WCAG AA) in both UIs; live test in the browser (Chrome: login card and top bar in both UIs through the gateway, Inter loaded under the CSP)
- [x] **Student pages** ([decision 035](docs/decisions/035-student-pages.md))
  - [x] docs: decision 035, READMEs (student-ui, curriculum, schedule, people), spec, roadmap
  - [x] curriculum-service `GET /students/{id}/overview` (current semester rule, tests)
  - [x] schedule-service `?course_id=` several ids, people-service `?id=` several ids (at most 50, tests)
  - [x] student-ui: React Router, tabs, Timetable, My courses, My programme, Profile; Table, Badge, Skeleton in both UIs; copy test allows the per-UI paths
  - [x] timetable with dates: week view, Previous / This week / Next, month calendar, URL keeps the view (Chrome check 2026-11-05)
  - [x] tests (Vitest: pages, empty state, 503 alert, navigation); live test in Chrome (all four tabs for a seed student, 4 data calls all `200`, phone layout; found and fixed: the gateway did not route `/api/curriculum/students`)
- [x] **Trusted local certificates** (roadmap 56, [decision 054](docs/decisions/054-local-certificates-mkcert.md))
  - [x] docs: decision 054, setup, gateway README
  - [x] `make certs`, certificate step in `make up`, `TLSStore` in the gateway chart, vital tests
  - [x] live test with mkcert on Windows; macOS and Linux still untested

---

## Later

Not built yet, with how each item fits: [docs/future-work.md](docs/future-work.md).
