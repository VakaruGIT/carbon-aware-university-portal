# 038. attendance-service: rotating HMAC-signed QR codes, roster copied at session open

- Status: Accepted; amended by [041](041-check-in-names-and-teacher-scope.md) (roster), [042](042-anomaly-service.md) (records, history) and [052](052-holidays.md) (no session on a holiday)
- Date: 2026-11-07

## Context

Spec L1, UC7: at class start the teacher shows a QR code that changes every few seconds; the
students scan it with their phone and are marked present. It is the first **critical** service
(CLAUDE.md rule 4, N4): it must keep working at the peak (a whole class checks in within a
minute) and whatever the grid does. Placement is decided in [decision 037](037-critical-anchor-deployment.md).

What the service needs from others:

- the class (course, teacher) — schedule-service `GET /classes/{id}` (decision 032);
- who is enrolled in the course — curriculum-service `GET /course-enrolments?course_id=` (031);
- who the caller is — the access token (`auth.py`, decisions 019, 024; own-data helpers, 036).

## Decision

A new FastAPI service `attendance-service` (database `attendance`, decision 013; SQLAlchemy and
Alembic, decision 018; `auth.py` with the helpers of decision 036). Through the gateway:
`/api/attendance/...`.

### Session, roster, check-in

- A **session** is one sitting of a class: the teacher of the class (or an admin) opens it. It
  stays open for `SESSION_MINUTES` (default 15) or until the teacher closes it. At most one open
  session per class (`409 session_already_open`).
- On open the service reads the class from schedule-service and **copies the roster**: the ids
  of all students enrolled in the class's course, read page by page from curriculum-service with
  the teacher's token (teachers read all enrolments, decision 036). It stores the session and its
  roster in one transaction; if a service is down or answers badly → `503`, nothing stored.
  Unknown class → `422 unknown_class`; a teacher who does not teach the class → `403`.
- A **check-in** needs only the student's token and the code, and the service's own database:
  no call to another service on the hot path.

### The rotating code

- `code = <session_id>.<window>.<mac>`, where `window = floor(unix_time / ROTATE_SECONDS)`
  (default 10 s) and `mac` is HMAC-SHA256 over `<session_id>.<window>` with the key `QR_KEY`,
  truncated to 16 bytes, base64url. The teacher UI renders the string as a QR image.
- Valid: the `mac` matches (constant-time compare) and `window` is the current or the previous
  one, so a code lives at most 2 × 10 s. The code is checked **before the database is read**, so
  junk codes at the peak cost no query.
- Nothing is stored per window: any replica, also the anchor in another region, computes and
  checks the same codes from the key and the clock.
- `QR_KEY` (at least 32 random bytes) comes from a Kubernetes Secret (rule 8); the service does
  not start without it. Changing it invalidates the codes on screen (the next rotation fixes it).

### Check-in rules, in order

| Check                                            | Answer                        |
| ------------------------------------------------ | ----------------------------- |
| caller is not a `student`, or has no `person_id` | `403 forbidden`               |
| bad, tampered or expired code (one message)      | `422 invalid_code`            |
| session closed or past `closes_at`               | `409 session_closed`          |
| student not on the session's roster              | `403 not_on_roster`           |
| already checked in to this session               | `409 already_checked_in`      |
| otherwise                                        | `201`, the check-in is stored |

The answer never says _why_ a code was invalid (tampered and expired look the same).

### API

| Method | Path                            | Who                                 | What                                           |
| ------ | ------------------------------- | ----------------------------------- | ---------------------------------------------- |
| `POST` | `/sessions`                     | teacher of the class, admin         | open a session `{class_id}`; copies the roster |
| `GET`  | `/sessions`                     | teacher (own sessions), admin (all) | list; `?class_id=`, `?open=true`               |
| `GET`  | `/sessions/{id}`                | teacher of the session, admin       | session, roster size, check-in count           |
| `GET`  | `/sessions/{id}/code`           | teacher of the session, admin       | current code, seconds until it rotates         |
| `POST` | `/sessions/{id}/close`          | teacher of the session, admin       | close now                                      |
| `GET`  | `/sessions/{id}/check-ins`      | teacher of the session, admin       | who checked in, when                           |
| `POST` | `/check-ins`                    | student                             | check in `{code}`                              |
| `GET`  | `/check-ins`                    | student (own, 036), teacher, admin  | list; `?session_id=`, `?student_id=`           |
| `GET`  | `/health`, `/ready`, `/metrics` | —                                   | liveness, database check, Prometheus           |

"Teacher of the class / session" = the token's `person_id` equals the class's `teacher_id`
(copied into the session at open).

### Data (database `attendance`)

- `sessions`: `id`, `class_id`, `course_id`, `teacher_id` (copied, no foreign key: other
  services), `opened_at`, `closes_at`, `closed_at` (null while open), `created_at`.
- `roster`: `session_id` FK, `student_id`; primary key `(session_id, student_id)`.
- `check_ins`: `id`, `session_id`, `student_id`, `checked_at`; unique `(session_id, student_id)`;
  foreign key `(session_id, student_id)` → `roster`, so the database itself refuses a check-in of
  a student who is not on the roster.

### Metrics

`attendance_check_ins_total{result}` with `result` a `StrEnum` (`ok`, `invalid_code`,
`session_closed`, `not_on_roster`, `already_checked_in`, `forbidden`),
`attendance_sessions_opened_total`, and the HTTP metrics every service has.

### Tests (vital paths)

Code: valid now and one window back; older, tampered, other session, other key → `invalid_code`.
Check-in: every row of the rules table, in order; nothing stored on a refusal; two check-ins at
once → one `201`, one `409`. Open: teacher of the class only; unknown class `422`; schedule- or
curriculum-service down → `503` and nothing stored; a roster over several pages; second open →
`409`. Close and expiry. Own data: a student's `GET /check-ins` holds only their rows. Migrations
up and down. All with mocked HTTP and test tokens, no cluster.

## Why

- **HMAC, not a signed JWT in the QR.** Only attendance-service makes and checks the code, so a
  shared key is enough; the code stays short (a small, easy-to-scan QR), and checking it is one
  hash. An RS256 JWT would need a key pair for a check that never leaves the service.
- **Time windows, not stored codes.** A stored code per rotation means a database write every
  10 s per session and a read per scan; windows derived from the clock need neither, and every
  replica agrees without talking to the others.
- **10 s rotation, two windows accepted.** Short enough that a photo sent to a friend at home is
  stale in about 20 s; long enough for a slow phone camera and network. Both are settings.
- **Roster copied at open, not asked on every check-in** (chosen in the planning of this step).
  The peak then touches no other service: curriculum-service is not critical and may be moved or
  scaled down; a critical service must not wait on it. Up to 300 calls per minute become one
  paged read per session.
- **A time-boxed session, not the class's weekday and times.** The teacher decides when the
  sitting starts (late start, make-up session, demo on any day). Holidays are added by decision 052;
  cancelled sessions are not built yet.
- **Database rule for the roster.** The composite foreign key and the unique pair make the two
  important rules hold even under concurrent requests, without locks in the code.

## Trade-offs

- A student who is in the room can pass the code to a friend outside for about 20 s. No location
  or Wi-Fi check; accepted for the course project.
- A student enrolled in the course after the session was opened is not on its roster
  (`not_on_roster`); the teacher closes and reopens the session.
- The teacher of a session is the one of the class at open time; a later teacher change does not
  move open sessions (they last 15 minutes).
- The check-in path still needs PostgreSQL on the platform node and a cached signing key of
  auth-service (decision 024); both stay in place (rule 5), but PostgreSQL is a single instance.
- Replica clocks must agree within a few seconds; true on one k3d host.
- Teachers see the check-ins of their own sessions only through `/sessions/{id}/check-ins`, but
  `GET /check-ins` lets any teacher filter by any student, like the other reads of decision 036.
