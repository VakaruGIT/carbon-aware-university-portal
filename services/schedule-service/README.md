# schedule-service

Roadmap steps 17, 23, 26, 53 and 55. Decisions: [052 — holidays](../../docs/decisions/052-holidays.md), [050 — teachers write only their own classes](../../docs/decisions/050-teachers-write-own-classes.md), [032 — classes belong to a course](../../docs/decisions/032-schedule-on-courses.md), [029 — renamed from class-service](../../docs/decisions/029-schedule-service.md),
[021 — class-service](../../docs/decisions/021-class-service.md),
[013 — database per service](../../docs/decisions/013-postgres-one-instance-db-per-service.md),
[012 — HTTP between services](../../docs/decisions/012-http-rest-between-services.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[018 — SQLAlchemy, psycopg, Alembic](../../docs/decisions/018-data-access-sqlalchemy-alembic.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md).
Spec: P3 in [spec.md](../../docs/spec.md). Database: [postgres chart](../../deploy/helm/postgres/README.md).

Stores **rooms**, weekly **classes** and **holidays** and serves them over REST. A class is one weekly session
of a **course** of [curriculum-service](../curriculum-service/README.md) (a subject taught in a
semester by one teacher) in one room, on one weekday, from start to end time. On create,
schedule-service asks curriculum-service for the course and copies its teacher and semester onto
the class. Two classes of the same semester never use the same room or teacher at the same time.
A holiday is a first day and a number of days; on those days the timetable shows no classes and
attendance-service opens no check-in (decision 052).

Stateless, so it is **carbon-aware** and the region-scheduler moves it between regions; its
data lives in PostgreSQL on the platform node (database `schedule`, role `schedule`).

> Status: done. Live-tested in k3d through the gateway: 120 seed classes without a clash,
> `room_busy`, `unknown_course`, `course_has_classes`, holidays, teacher and admin rights
> (decision 050), a region move with no failed request, `postgres-0` deleted → `/ready` `503`, no
> restarts, data kept.

## API

Follows decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors,
`limit` / `offset` lists.

| Method           | Path                        | What it does                                                                                                                                                    | Success            |
| ---------------- | --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------ |
| `GET`            | `/rooms`                    | list; filter `?building=`; `?limit=50&offset=0`                                                                                                                 | `200`              |
| `POST`           | `/rooms`                    | create                                                                                                                                                          | `201` + `Location` |
| `GET`            | `/rooms/{id}`               | read one                                                                                                                                                        | `200`              |
| `PATCH`          | `/rooms/{id}`               | change the fields that are sent                                                                                                                                 | `200`              |
| `DELETE`         | `/rooms/{id}`               | delete (`409 room_in_use` if a class uses it)                                                                                                                   | `204`              |
| `GET` … `DELETE` | `/classes`, `/classes/{id}` | the same five calls; filters `?course_id=` (repeat it for several courses, at most 50; decision 035), `?semester_id=`, `?teacher_id=`, `?room_id=`, `?weekday=` | as above           |
| `GET`            | `/holidays`                 | all holidays by first day; `?date=2026-12-24` gives only those that cover that day (decision 052)                                                               | `200`              |
| `POST`           | `/holidays`                 | `{name, start_date, days}` (1–60 days); the answer adds `end_date` and `days`, as the list; admin only                                                          | `201` + `Location` |
| `PATCH`/`DELETE` | `/holidays/{id}`            | change name, first day or days (the length is kept when only the first day moves); delete; admin only                                                           | `200` / `204`      |
| `GET`            | `/health`                   | the process is alive — Kubernetes liveness                                                                                                                      | `200`              |
| `GET`            | `/ready`                    | the database answers — Kubernetes readiness                                                                                                                     | `200` / `503`      |
| `GET`            | `/metrics`                  | Prometheus metrics                                                                                                                                              | `200`              |

Room:

```json
{
  "id": "0c9e0a52-7a39-4f4e-8a35-0a1d2b3c4d5e",
  "name": "A101",
  "building": "Main building",
  "capacity": 40,
  "created_at": "2026-10-27T09:00:00Z",
  "updated_at": "2026-10-27T09:00:00Z"
}
```

Class:

```json
{
  "id": "7d1f6b3e-2c44-4a0e-9d52-3e6f7a8b9c0d",
  "course_id": "5a7c2e10-9b3d-4f1a-8c6e-2d4f6a8b0c1e",
  "semester_id": "9e1d3c5b-7a2f-4e6d-8b0a-1c3e5f7a9b2d",
  "teacher_id": "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f",
  "room_id": "0c9e0a52-7a39-4f4e-8a35-0a1d2b3c4d5e",
  "weekday": "monday",
  "start_time": "08:00",
  "end_time": "11:00",
  "created_at": "2026-10-27T09:05:00Z",
  "updated_at": "2026-10-27T09:05:00Z"
}
```

| Field                             | Rules                                                                                               |
| --------------------------------- | --------------------------------------------------------------------------------------------------- |
| room `name`                       | required, 1–100 characters after trimming, unique ignoring case (`409 room_name_taken`)             |
| room `building`                   | required, 1–100 characters                                                                          |
| room `capacity`                   | required, integer from 1 to 100000                                                                  |
| class `course_id`                 | required UUID of a course in curriculum-service (`422 unknown_course`); cannot change with `PATCH`  |
| class `teacher_id`, `semester_id` | copied from the course on create; never accepted from the client                                    |
| class `room_id`                   | required UUID of an existing room (`422 unknown_room` otherwise)                                    |
| class `weekday`                   | required, `Weekday` enum: `monday` … `sunday`                                                       |
| class `start_time`, `end_time`    | required `HH:MM` (24 h, campus local time, no seconds, no time zone); `end_time` after `start_time` |
| `id`, `created_at`, `updated_at`  | set by the service; never accepted from the client                                                  |

Errors (examples; the full list is in decision 017):

| Case                                                                                      | Status | `type`                             |
| ----------------------------------------------------------------------------------------- | ------ | ---------------------------------- |
| unknown id                                                                                | `404`  | `not_found`                        |
| id is not a UUID, capacity ≤ 0, end before start, bad weekday                             | `422`  | `validation_error` (with `errors`) |
| `course_id` not found in curriculum-service                                               | `422`  | `unknown_course`                   |
| same room, same semester, same weekday, overlapping time (create or `PATCH`)              | `409`  | `room_busy`                        |
| same teacher, same semester, same weekday, overlapping time (create or `PATCH`)           | `409`  | `teacher_busy`                     |
| `room_id` not found                                                                       | `422`  | `unknown_room`                     |
| room name already used                                                                    | `409`  | `room_name_taken`                  |
| delete a room that a class uses                                                           | `409`  | `room_in_use`                      |
| body is not valid JSON                                                                    | `400`  | `malformed_request`                |
| database not reachable (`/ready`, any call)                                               | `503`  | `service_unavailable`              |
| curriculum-service unreachable, slow or any answer except `200` / `404` (`POST /classes`) | `503`  | `service_unavailable`              |

Times overlap when `start < other.end and other.start < end`: 08:00–11:00 and 11:00–14:00 do not
overlap. `room_busy` is checked first. No response ever contains SQL, driver text or
curriculum-service internals.

**Login ([decision 024](../../docs/decisions/024-shared-jwt-check.md), roadmap step 21).** Every
route except `/health`, `/ready` and `/metrics` needs `Authorization: Bearer <access token>`
from auth-service, checked by `app/auth.py` (same file as in people-service):

| Call                                   | `student` | `teacher`                                | `admin` |
| -------------------------------------- | --------- | ---------------------------------------- | ------- |
| `GET` (list, read)                     | yes       | yes                                      | yes     |
| `POST /classes`, `PATCH /classes/{id}` | `403`     | only for a course they teach, else `403` | yes     |
| `DELETE /classes/{id}`                 | `403`     | `403`                                    | yes     |
| `POST`, `PATCH`, `DELETE /rooms`       | `403`     | `403`                                    | yes     |
| `POST`, `PATCH`, `DELETE /holidays`    | `403`     | `403`                                    | yes     |

"A course they teach" = the course's teacher is the `person_id` of the token
([decision 050](../../docs/decisions/050-teachers-write-own-classes.md)).

No or a bad token → `401 unauthorized`; wrong role → `403 forbidden`; no public key fetchable
(auth-service down at start, or a token with a new key while it is down) → `503`. The caller's token is passed on to
curriculum-service in the course lookup; if curriculum-service refuses it (`401`) the answer is `401`, not `503`. `/docs` has an **Authorize** button (paste a token).

## Data

Three tables in the database `schedule`.

| Table      | Columns                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `rooms`    | `id uuid` PK default `gen_random_uuid()`, `name` (unique on `lower(name)`), `building`, `capacity` (`CHECK capacity > 0`), `created_at`, `updated_at` (`timestamptz`)                                                                                                                                                                                                                                                        |
| `classes`  | `id uuid` PK, `course_id uuid`, `semester_id uuid`, `teacher_id uuid` (all three **without foreign key**: they are in curriculum-service and people-service), `room_id` FK → `rooms.id` `ON DELETE RESTRICT`, `weekday` (`CHECK` in `monday` … `sunday`), `start_time`, `end_time` (`CHECK end_time > start_time`), `created_at`, `updated_at`; indexes on `course_id` and on `(semester_id, weekday)` for the overlap check |
| `holidays` | `id uuid` PK, `name`, `start_date`, `end_date` (`date`, `CHECK end_date >= start_date`), `created_at`, `updated_at`; index on `(start_date, end_date)`; migration `0003` (decision 052)                                                                                                                                                                                                                                      |

`weekday` is stored as text, with a `CHECK` for the `Weekday` values. The checks (`capacity > 0`,
`end_time > start_time`, weekday) are in the database too, so a script or a psql session cannot break
them. `updated_at` follows the people-service rule (database clock, no trigger).

Other services keep only the **id** of a class or room and never read these tables (rule 2).

## Migrations and test data

- Schema: Alembic, `migrations/`. `0001` creates rooms and classes. `0002` **deletes every
  class** (seed data without a course, decision 032), drops `name`, adds `course_id` and
  `semester_id`; its downgrade restores the columns but not the deleted rows. `0003` adds
  `holidays` (decision 052).
- A Helm **hook Job** (`pre-install`, `pre-upgrade`) runs `alembic upgrade head` before the
  new pods start (decision 018).
- No demo data: the service starts empty. Test data comes only from `make seed`
  ([decision 030](../../docs/decisions/030-one-seed.md)), through this API.

## Configuration (environment variables)

| Variable                 | Default                          | Meaning                                                                                                                   |
| ------------------------ | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`           | —                                | `postgresql+psycopg://schedule:<password>@postgres:5432/schedule`, built by the chart from the Secret `postgres-schedule` |
| `CURRICULUM_SERVICE_URL` | `http://curriculum-service:8000` | where courses are looked up (`GET /courses/{id}`)                                                                         |
| `CURRICULUM_TIMEOUT`     | `2`                              | seconds to wait for curriculum-service before answering `503`                                                             |
| `AUTH_SERVICE_URL`       | `http://auth-service:8000`       | where the public key is fetched (`/.well-known/jwks.json`); set by the chart                                              |
| `AUTH_TIMEOUT`           | `2`                              | seconds to wait for auth-service                                                                                          |
| `PORT`                   | `8000`                           | HTTP port                                                                                                                 |

No password is in the repo or the image. The service starts even when PostgreSQL or
curriculum-service is not reachable and recovers without a restart.

## Metrics

| Metric                    | Labels                      | Meaning                                                                      |
| ------------------------- | --------------------------- | ---------------------------------------------------------------------------- |
| `schedule_requests_total` | `method`, `route`, `status` | requests served; `route` is the pattern (`/classes/{id}`), never the real id |
| `schedule_up`             | —                           | `1` when the last database check worked                                      |

Traces go to Tempo through `app/tracing.py` (decision 049); `/health`, `/ready` and `/metrics`
are not traced.

## Kubernetes (chart `deploy/helm/schedule-service/`)

Same as [people-service](../people-service/README.md#kubernetes-chart-deployhelmpeople-service):
`carbon-aware: "true"` on the Deployment, **no** `affinity` or `nodeSelector` (rule 6), 2
replicas, `RollingUpdate` with `maxUnavailable: 0`, readiness `GET /ready`, liveness
`GET /health`, ClusterIP `schedule-service:8000` without Ingress, `ServiceMonitor`, migration hook
Job pinned to `role=platform`, non-root with read-only filesystem. The database password comes
from the Secret `postgres-schedule` only.

```sh
make postgres-up
make deploy SERVICE=schedule-service     # builds the image, loads it into k3d, installs the chart
kubectl -n carbon-portal port-forward svc/schedule-service 8002:8000   # then http://localhost:8002/docs
```

## Why

- **Why look the course up on write and not on read?** A curriculum-service outage must not take
  the class list down. Reads only use our own database.
- **Why copy the teacher and semester?** The overlap check and the lists need them on every row;
  asking curriculum-service per row would make reads depend on it. The copy stays right because
  curriculum-service refuses a teacher change while the course has classes (decision 031).
- **Why no foreign key on `course_id`, `semester_id`, `teacher_id`?** They live in other
  databases, and rule 2 forbids sharing a schema. The check is an HTTP call instead.
- **Why `422` for an unknown course and `503` for an unreachable curriculum-service?** The first
  is the caller's mistake and retrying will not help; the second is temporary and retrying may.
- **Why a lock per semester?** Two writes at the same moment could both find no overlap and
  both save. Each class write takes a PostgreSQL transaction lock for its semester
  (`pg_advisory_xact_lock`) before the overlap check, so the second one waits and then sees the
  first. Writes of other semesters do not wait.
- **Why rooms and classes in one service?** They are edited together and a class cannot exist
  without a room. A second service would only add a network call.
- **Why the overlap check in the API?** A wrong timetable must not be possible through any
  client, not only through the seed (decision 032). Student clashes and room capacity are left
  to a timetable solver ([future work](../../docs/future-work.md)).
- **Why a login check?** `auth.py` (decisions 019, [024](../../docs/decisions/024-shared-jwt-check.md)):
  reads need any login; a teacher may create and change classes of their own courses; rooms,
  holidays and class deletes are admin only (decision 050). The gateway publishes the routes.
- **Why forward the caller's token to curriculum-service?** The caller of every write is
  already a teacher or admin and may read courses, so no service account or extra secret is
  needed.
- **Why PATCH only and not PUT?** Decision 017.

## Tests

`uv run pytest` in this folder. Vital paths only. The tests start a throwaway PostgreSQL in
Docker (as people-service) and apply the real Alembic migrations. curriculum-service is
**mocked** (no cluster, no internet). Class tests: `tests/test_classes.py`; holidays:
`tests/test_holidays.py` (first day + days, first and last day count, `?date=`, 1–60, admin only).

| Test                     | Checks                                                                                                                                                                                                                                                          |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| create and read          | room and class: `201` with `Location`; `GET` returns the same; UUID ids, UTC timestamps                                                                                                                                                                         |
| capacity                 | `capacity` 0 or negative → `422`; and the database `CHECK` refuses it in direct SQL                                                                                                                                                                             |
| time order, weekday      | `end_time` not after `start_time` or bad weekday → `422`; and the database `CHECK`s refuse them                                                                                                                                                                 |
| course lookup            | teacher and semester copied from the course; `teacher_id` or `name` in the body → `422`; unknown course → `422 unknown_course`; curriculum-service down or slow → `503`; no class saved                                                                         |
| semester lock            | a second write for the same semester waits for the first, then sees its class (`409`); the test fails without the lock                                                                                                                                          |
| overlaps                 |  same room or teacher, same semester and weekday, overlapping time → `409 room_busy` / `teacher_busy`, also on `PATCH`; touching times (11:00 / 11:00) and another semester are fine                                                                            |
| room rules               | duplicate name (any case) → `409`; delete a room that a class uses → `409 room_in_use`                                                                                                                                                                          |
| list and update          | `limit`, `offset`, `total`, filters (also `course_id`, `semester_id`); PATCH changes only the sent fields; `course_id` cannot change                                                                                                                            |
| reads without curriculum | `GET` and `DELETE /classes` work while curriculum-service is down                                                                                                                                                                                               |
| error shape              | unknown id → `404`, bad JSON → `400`; all `application/problem+json`, no SQL text                                                                                                                                                                               |
| migrations               | upgrade creates rooms, classes and holidays, downgrade removes them; `0002` deletes old classes and the models match the migrations                                                                                                                             |
| login check              | no / expired / forged token, other `alg`, wrong `aud` / `iss` / `kid` → `401`; student write → `403`; teacher: class of another teacher's course, class delete, room write → `403`; auth-service down → `503`; key cached; no refetch flood (as people-service) |
| token forwarding         | curriculum-service gets the caller's token; a failing check logs no token                                                                                                                                                                                       |
| readiness                | `/ready` is `200` with the database and `503` when it is unreachable                                                                                                                                                                                            |

`deploy/tests` also checks the chart (carbon-aware without placement fields, migration Job on
the platform node, only `postgres-schedule` is read; the `ServiceMonitor` guard is in
`test_charts.py`).

## Done when (tested locally before merge)

1. `make deploy SERVICE=schedule-service`: 2 pods `Ready`, migration Job completed (old classes
   gone); `make seed` creates the 120 sessions of the 60 courses without a clash.
2. Through the gateway: create, read, change and delete a class of a course; a random
   `course_id` gives `422 unknown_course`; the same room at the same time gives `409 room_busy`;
   a teacher change in curriculum-service is refused with `409 course_has_classes`.
3. **Region move** with the region-scheduler (as people-service): 0 failed requests.
4. **Outages:** delete `postgres-0` → `/ready` is `503`, no restarts, recovery without restart;
   scale curriculum-service to 0 → class lists still work, creating a class gives `503`.
5. All tests pass; `ruff`, `prettier` and `helm lint` are clean; checked on Linux, macOS and
   Windows (CLAUDE.md portability rule).

## Trade-offs

- Every login can read all classes and rooms (decision 024); a student's own week comes from
  their enrolments.
- A teacher cannot delete a class or touch rooms (decision 050); they ask an admin.
- A teacher deleted in people-service or a course deleted in curriculum-service leaves a dangling
  id; the UIs must handle it.
- Student clashes are not checked (only the seed avoids them); no room capacity check.
- Creating a class needs curriculum-service to be up; `PATCH` and reads do not.
- Breaking change for `/classes`: `name` and `teacher_id` are no longer accepted.
- Offset lists can skip or repeat rows while data changes (decision 017).
