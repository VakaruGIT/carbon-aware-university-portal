# attendance-service

Roadmap steps 31 (service), 32 (chart), 38 (history for the AI scan) and 55 (no check-in on a
holiday); all done. Decisions: [042 — anomaly-service](../../docs/decisions/042-anomaly-service.md), [038 — attendance-service](../../docs/decisions/038-attendance-service.md),
[055 — moves like the other services](../../docs/decisions/055-attendance-moves-without-anchor.md),
[036 — students read own data](../../docs/decisions/036-students-read-own-data.md),
[024 — shared JWT check](../../docs/decisions/024-shared-jwt-check.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[018 — SQLAlchemy, psycopg, Alembic](../../docs/decisions/018-data-access-sqlalchemy-alembic.md).
Spec: L1, N4 in [spec.md](../../docs/spec.md). Use case: UC7 in [use-cases.md](../../docs/use-cases.md).

**QR check-in.** A teacher opens a session for one of their classes; the service copies the
course's roster and shows a code that changes every 10 s; students scan it and are marked present.

It is the first **critical** service (CLAUDE.md rule 4): never scaled down for carbon. Both replicas
follow the green region, with a rolling update that keeps replicas ready (decision 055). A check-in needs only the token, the code and this
service's database: no call to another service (the auth-service public key is cached).

## API

Decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors, `limit` /
`offset` lists. Through the gateway: `/api/attendance/<path>`.

| Method | Path                            | Who                                                             | What it does                                                   |
| ------ | ------------------------------- | --------------------------------------------------------------- | -------------------------------------------------------------- |
| `POST` | `/sessions`                     | teacher of the class, admin                                     | open a session `{class_id}` for 15 min; copies the roster      |
| `GET`  | `/sessions`                     | teacher (own), admin (all)                                      | list; `?class_id=`, `?open=true`                               |
| `GET`  | `/sessions/{id}`                | teacher of the session, admin                                   | session, `roster_size`, `check_in_count`                       |
| `GET`  | `/sessions/{id}/code`           | teacher of the session, admin                                   | `{code, expires_in}`: the current code and seconds to rotation |
| `POST` | `/sessions/{id}/close`          | teacher of the session, admin                                   | close now                                                      |
| `GET`  | `/sessions/{id}/check-ins`      | teacher of the session, admin                                   | who checked in, when                                           |
| `GET`  | `/sessions/{id}/roster`         | teacher of the session, admin (decision 041)                    | the student ids copied at open                                 |
| `POST` | `/check-ins`                    | student                                                         | check in `{code}`                                              |
| `GET`  | `/check-ins`                    | student (own rows), teacher (own sessions, decision 041), admin | list; `?session_id=`, `?student_id=`                           |
| `GET`  | `/records`                      | admin (decision 042)                                            | one row per roster entry; `?from=` (required), `?to=` (now)    |
| `POST` | `/history`                      | admin, only with `ALLOW_HISTORY_IMPORT=true` (decision 042)     | store past sessions `{sessions: [...]}`, at most 50            |
| `GET`  | `/health`, `/ready`, `/metrics` | —                                                               | liveness, database check, Prometheus                           |

Session:

```json
{
  "id": "2b6f0c1e-4d3a-4e55-9b0e-1a2f3c4d5e60",
  "class_id": "7d1f6b3e-2c44-4a0e-9d52-3e6f7a8b9c0d",
  "course_id": "5a7c2e10-9b3d-4f1a-8c6e-2d4f6a8b0c1e",
  "teacher_id": "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f",
  "opened_at": "2026-11-09T08:02:00Z",
  "closes_at": "2026-11-09T08:17:00Z",
  "closed_at": null,
  "roster_size": 30,
  "check_in_count": 27
}
```

Code: `{"code": "2b6f0c1e-….178905432.q3Jx…", "expires_in": 7}`. The teacher UI turns the string
into a QR image; the student UI reads it with the camera and sends it unchanged.

### Errors (examples)

| Case                                                     | Status | `type`                 |
| -------------------------------------------------------- | ------ | ---------------------- |
| open: class not in schedule-service                      | `422`  | `unknown_class`        |
| open: caller does not teach the class                    | `403`  | `forbidden`            |
| open: the class already has an open session              | `409`  | `session_already_open` |
| open: today is a holiday in schedule-service (052)       | `409`  | `holiday`              |
| open: schedule- or curriculum-service down or bad answer | `503`  | `service_unavailable`  |
| check-in: not a student, or no `person_id`               | `403`  | `forbidden`            |
| check-in: bad, tampered or expired code                  | `422`  | `invalid_code`         |
| check-in: session closed or past `closes_at`             | `409`  | `session_closed`       |
| check-in: student not on the roster                      | `403`  | `not_on_roster`        |
| check-in: second check-in to the same session            | `409`  | `already_checked_in`   |
| code: session closed                                     | `409`  | `session_closed`       |

Check-in checks run in this order; the code is checked before the database is read.

### History for the AI scan (decision 042)

`GET /records` is the one read of anomaly-service: the finished sessions opened in `[from, to)`,
oldest first, one row per roster entry, `limit` default 200. A session still open is left out: its
students who have not checked in yet are not absent.

```json
{
  "session_id": "…",
  "course_id": "…",
  "teacher_id": "…",
  "opened_at": "2026-11-09T08:00:00Z",
  "student_id": "…",
  "present": true,
  "minutes_late": 3.5
}
```

`POST /history` takes past sessions with `class_id`, `course_id`, `teacher_id`, `opened_at` (with
a time zone), `roster` and `check_ins` (`student_id`, `checked_at`). The rules of a real session
hold: over before now, check-ins only of roster students, once each, while it was open; otherwise
`422` and nothing is stored. A session with the same class and start time is skipped (`existing`).
A unique constraint on (class, start time) stops two imports at once from storing a session twice
(`409 history_conflict`: send again). It answers `403 history_import_off` unless
`ALLOW_HISTORY_IMPORT=true`; only `make seed` sets it, while it runs (`make history-off` closes it
by hand, e.g. after Ctrl+C). Real check-ins always use the QR code. Neither route is on the gateway's allow-list (decision 025): they
are reachable only inside the cluster.

## Data

Database `attendance` in the shared PostgreSQL (decision 013), migrations with Alembic (hook Job).

| Table       | Columns                                                                                                                                                                                               |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sessions`  | `id`, `class_id`, `course_id`, `teacher_id` (copied from schedule-service, no foreign key), `opened_at`, `closes_at`, `closed_at`, `created_at`; index on `opened_at`, unique `(class_id, opened_at)` |
| `roster`    | `session_id` FK → `sessions`, `student_id`; primary key `(session_id, student_id)`                                                                                                                    |
| `check_ins` | `id`, `session_id`, `student_id`, `checked_at`; unique `(session_id, student_id)`; FK `(session_id, student_id)` → `roster`                                                                           |

## Configuration (environment variables)

| Variable                 | Default                          | Meaning                                              |
| ------------------------ | -------------------------------- | ---------------------------------------------------- |
| `DATABASE_URL`           | —                                | from Secret `postgres-attendance`                    |
| `QR_KEY`                 | —                                | HMAC key, at least 32 bytes, from a Secret; required |
| `ROTATE_SECONDS`         | `10`                             | how often the code changes                           |
| `SESSION_MINUTES`        | `15`                             | how long a session stays open                        |
| `AUTH_SERVICE_URL`       | `http://auth-service:8000`       | JWKS (decision 024)                                  |
| `SCHEDULE_SERVICE_URL`   | `http://schedule-service:8000`   | the class, on open                                   |
| `CURRICULUM_SERVICE_URL` | `http://curriculum-service:8000` | the roster, on open                                  |
| `SERVICE_TIMEOUT`        | `2`                              | seconds per call to another service                  |
| `AUTH_TIMEOUT`           | `2`                              | seconds to wait for auth-service                     |
| `ALLOW_HISTORY_IMPORT`   | `false`                          | opens `POST /history` (chart `historyImport`)        |

## Metrics

| Metric                             | Labels                      | Meaning                                                                                    |
| ---------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------ |
| `attendance_check_ins_total`       | `result`                    | `ok`, `invalid_code`, `session_closed`, `not_on_roster`, `already_checked_in`, `forbidden` |
| `attendance_sessions_opened_total` | —                           | sessions opened                                                                            |
| `attendance_requests_total`        | `method`, `route`, `status` | requests served, as in the other services                                                  |
| `attendance_up`                    | —                           | `1` when the last database check worked                                                    |

## Kubernetes (chart `deploy/helm/attendance-service/`, step 32)

One carbon-aware Deployment with 2 replicas, moved by the region-scheduler (decision 055). A
Service, a `PodDisruptionBudget` with
`minAvailable: 1`, the migration hook Job on the platform node, Secrets `postgres-attendance` and
`attendance-qr-key`. Gateway routes `/api/attendance/sessions…` and `/api/attendance/check-ins`.

- `make up` creates the Secret `attendance-qr-key` once (`make attendance-secrets`: 32 random
  bytes, hex) and deploys the chart with the other services.
- **An existing cluster** has no database `attendance` yet: `make up` skips Postgres when it is
  installed, so run `make postgres-up` once (creates the Secret `postgres-attendance` and the
  database), `make attendance-secrets` (the QR key), then `make gateway-up` (the new routes) and
  `make deploy SERVICE=attendance-service`. Without the Secret the pods stay in
  `CreateContainerConfigError` and the deploy times out.
- Chart tests (`deploy/tests/test_attendance_service.py`): one carbon-aware
  Deployment without affinity, no anchor, Service and PDB over its pods, only
  its own Secrets (the migration Job gets no QR key), settings, probes, migration hook.

## Why

- **Why no copy that stays in place?** Until decision 055 one replica (the anchor) was pinned to
  `central`. It was hard to explain, did not help when the other replicas were in `central` too, and
  auth-service, which check-in needs for logins, had none. The price: if the node of the current
  region fails, check-in is down until the node returns or the scheduler moves the Deployment.
- **Why copy the roster at open?** At the peak a whole class checks in within a minute. With the
  roster local, a check-in needs no other service, so a moved or scaled-down curriculum-service
  cannot block a critical one.
- **Why HMAC and clock windows?** Short codes (easy QR), no database write per rotation, and every
  replica computes the same code. Details in decision 038.
- **Why an import route and not a script that writes into the database?** Rule 2: only this
  service writes its tables, and the import checks the same rules as a real session. It is off by
  default, so it cannot be used to fake attendance.
- **Why a 15-minute session and not the class times?** The teacher starts it when the class really
  starts; it also works for make-up sessions and for the demo on any day.

## Code layout

```text
app/
  main.py       app, /health, /ready, /metrics; refuses to start without QR_KEY
  sessions.py   /sessions: open (class + roster, refused on a holiday), list, read, code, close, check-ins
  history.py    /records and /history for the AI scan (decision 042)
  check_ins.py  /check-ins: the check-in rules in order, own-data list
  codes.py      the rotating HMAC code: make and verify, no database
  clients.py    schedule-service (class, holiday) and curriculum-service (roster, paged), on open only
  clock.py      the clock in one place (tests move it)
  auth.py       token check (copy, decisions 024, 036)
  tracing.py    OpenTelemetry traces to Tempo (decision 049)
  models.py, schemas.py, crud.py, db.py, errors.py, config.py, metrics.py
migrations/     Alembic, 0001: sessions, roster, check_ins; 0002: index and unique start per class
```

## Tests

`uv run pytest` in this folder (needs Docker: a throwaway PostgreSQL, as in the other services).
91 tests.

| Test       | Checks                                                                                                                                                                                                                                                            |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| code       | valid now and one window back; older, tampered, other session, other key → `invalid_code`                                                                                                                                                                         |
| check-in   | each rule in order; nothing stored on a refusal; two at once → one `201`, one `409`                                                                                                                                                                               |
| open       | teacher of the class only; unknown class `422`; schedule- / curriculum-service down → `503`, nothing stored; roster over pages; `409`                                                                                                                             |
| holiday    | a holiday that covers today → `409 holiday` with its name, nothing stored; the next day opens; schedule-service down → `503`                                                                                                                                      |
| close      | close and expiry → `session_closed` on check-in and on `/code`                                                                                                                                                                                                    |
| own data   | a student's `GET /check-ins` holds only their rows (decision 036)                                                                                                                                                                                                 |
| login      | no / bad token `401`; the token-check cases of decision 024                                                                                                                                                                                                       |
| history    | import off `403`; admin only; records: present / absent, lateness, `[from, to)`, paging, open sessions left out; concurrent duplicate `409`; same session twice skipped; a bad one (not on roster, twice, after close, not over yet, no time zone) stores nothing |
| migrations | upgrade creates the three tables, downgrade removes them; the roster foreign key refuses an unknown student                                                                                                                                                       |

## Done when (tested locally before merge)

1. Step 31 (done): all tests pass; `ruff` clean; the image builds, runs as a non-root user, refuses
   a short `QR_KEY`, and answers `/health` `200` and `/ready` `503` without a database.
2. Step 32: `make up`: 2 pods `Ready` (3 with the anchor until decision 055); a region move moves
   them one by one; through the gateway a teacher opens a session for a seed class, a
   seed student of the course checks in with the code (`201`), a second time `409`, a student of
   another programme `403 not_on_roster`; 0 failed check-ins during a region move.

## Trade-offs

See decision 038: the code can be shared for about 20 s; enrolments made after open are missed
until the session is reopened; the check-in path still needs PostgreSQL and a cached auth key.
