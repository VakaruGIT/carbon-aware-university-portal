# schedule-service

Formerly **class-service** (renamed in decision 029; behaviour unchanged).

Roadmap step 17. Decisions: [029 — renamed from class-service](../../docs/decisions/029-schedule-service.md),
[021 — class-service](../../docs/decisions/021-class-service.md),
[013 — database per service](../../docs/decisions/013-postgres-one-instance-db-per-service.md),
[012 — HTTP between services](../../docs/decisions/012-http-rest-between-services.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[018 — SQLAlchemy, psycopg, Alembic](../../docs/decisions/018-data-access-sqlalchemy-alembic.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md).
Spec: P3 in [spec.md](../../docs/spec.md). Database: [postgres chart](../../deploy/helm/postgres/README.md).

Stores **rooms** and weekly **classes** (one teacher, one room, one weekday, start and end
time) and serves them over REST. A class refers to its teacher by id; schedule-service asks
[people-service](../people-service/README.md) whether that teacher exists before it saves.

Stateless, so it is **carbon-aware** and the region-scheduler moves it between regions; its
data lives in PostgreSQL on the platform node (database `schedule`, role `schedule`).

> Status: implemented. Automated tests pass; live-tested on Linux in k3d on 2026-10-27: south → west move with 0 of 1421 requests failed, people-service at 0 replicas → `POST /classes` gives `503` while reads stay `200`, `postgres-0` deleted → `/ready` `503`, no restarts, data kept. macOS and Windows are untested.

## API

Follows decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors,
`limit` / `offset` lists.

| Method           | Path                        | What it does                                                          | Success            |
| ---------------- | --------------------------- | --------------------------------------------------------------------- | ------------------ |
| `GET`            | `/rooms`                    | list; filter `?building=`; `?limit=50&offset=0`                       | `200`              |
| `POST`           | `/rooms`                    | create                                                                | `201` + `Location` |
| `GET`            | `/rooms/{id}`               | read one                                                              | `200`              |
| `PATCH`          | `/rooms/{id}`               | change the fields that are sent                                       | `200`              |
| `DELETE`         | `/rooms/{id}`               | delete (`409 room_in_use` if a class uses it)                         | `204`              |
| `GET` … `DELETE` | `/classes`, `/classes/{id}` | the same five calls; filters `?teacher_id=`, `?room_id=`, `?weekday=` | as above           |
| `GET`            | `/health`                   | the process is alive — Kubernetes liveness                            | `200`              |
| `GET`            | `/ready`                    | the database answers — Kubernetes readiness                           | `200` / `503`      |
| `GET`            | `/metrics`                  | Prometheus metrics                                                    | `200`              |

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
  "name": "Distributed Systems",
  "teacher_id": "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f",
  "room_id": "0c9e0a52-7a39-4f4e-8a35-0a1d2b3c4d5e",
  "weekday": "monday",
  "start_time": "10:00",
  "end_time": "11:30",
  "created_at": "2026-10-27T09:05:00Z",
  "updated_at": "2026-10-27T09:05:00Z"
}
```

| Field                            | Rules                                                                                               |
| -------------------------------- | --------------------------------------------------------------------------------------------------- |
| room `name`                      | required, 1–100 characters after trimming, unique ignoring case (`409 room_name_taken`)             |
| room `building`                  | required, 1–100 characters                                                                          |
| room `capacity`                  | required, integer **greater than 0**                                                                |
| class `name`                     | required, 1–200 characters after trimming                                                           |
| class `teacher_id`               | required UUID; must exist in people-service (checked on create and when changed)                    |
| class `room_id`                  | required UUID of an existing room (`422 unknown_room` otherwise)                                    |
| class `weekday`                  | required, `Weekday` enum: `monday` … `sunday`                                                       |
| class `start_time`, `end_time`   | required `HH:MM` (24 h, campus local time, no seconds, no time zone); `end_time` after `start_time` |
| `id`, `created_at`, `updated_at` | set by the service; never accepted from the client                                                  |

Errors (examples; the full list is in decision 017):

| Case                                                                                      | Status | `type`                             |
| ----------------------------------------------------------------------------------------- | ------ | ---------------------------------- |
| unknown id                                                                                | `404`  | `not_found`                        |
| id is not a UUID, capacity ≤ 0, end before start, bad weekday                             | `422`  | `validation_error` (with `errors`) |
| `teacher_id` not found in people-service                                                  | `422`  | `unknown_teacher`                  |
| `room_id` not found                                                                       | `422`  | `unknown_room`                     |
| room name already used                                                                    | `409`  | `room_name_taken`                  |
| delete a room that a class uses                                                           | `409`  | `room_in_use`                      |
| body is not valid JSON                                                                    | `400`  | `malformed_request`                |
| database not reachable (`/ready`, any call)                                               | `503`  | `service_unavailable`              |
| people-service unreachable, slow or any answer except `200` / `404` (write to `/classes`) | `503`  | `service_unavailable`              |

No response ever contains SQL, driver text or people-service internals.

**Login ([decision 024](../../docs/decisions/024-shared-jwt-check.md), roadmap step 21).** Every
route except `/health`, `/ready` and `/metrics` needs `Authorization: Bearer <access token>`
from auth-service, checked by `app/auth.py` (same file as in people-service):

| Call                      | `student` | `teacher` | `admin` |
| ------------------------- | --------- | --------- | ------- |
| `GET` (list, read)        | yes       | yes       | yes     |
| `POST`, `PATCH`, `DELETE` | `403`     | yes       | yes     |

No or a bad token → `401 unauthorized`; wrong role → `403 forbidden`; no public key fetchable
(auth-service down at start, or a token with a new key while it is down) → `503`. The caller's token is passed on to
people-service in the teacher check; if people-service refuses it (`401`) the answer is `401`, not `503`. `/docs` has an **Authorize** button (paste a token).

## Data

Two tables in the database `schedule`.

| Table     | Columns                                                                                                                                                                                                                                                                            |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `rooms`   | `id uuid` PK default `gen_random_uuid()`, `name` (unique on `lower(name)`), `building`, `capacity` (`CHECK capacity > 0`), `created_at`, `updated_at` (`timestamptz`)                                                                                                              |
| `classes` | `id uuid` PK, `name`, `teacher_id uuid` (**no foreign key**: the teacher is in another database), `room_id` FK → `rooms.id` `ON DELETE RESTRICT`, `weekday` (`CHECK` in `monday` … `sunday`), `start_time`, `end_time` (`CHECK end_time > start_time`), `created_at`, `updated_at` |

`weekday` is stored as text, with a `CHECK` for the `Weekday` values. The checks (`capacity > 0`,
`end_time > start_time`, weekday) are in the database too, so a script or a psql session cannot break
them. `updated_at` follows the people-service rule (database clock, no trigger).

Other services keep only the **id** of a class or room and never read these tables (rule 2).

## Migrations and demo data

- Schema: Alembic, `migrations/`. The first migration creates both tables.
- A Helm **hook Job** (`pre-install`, `pre-upgrade`) runs `alembic upgrade head` before the
  new pods start (decision 018).
- Demo data: when `seed.enabled` is `true` the same Job runs `python -m app.seed`: 4 rooms
  and 5 classes. The seed pages through `GET /teachers` and matches the demo teachers by e-mail
  itself (no e-mail filter exists). Because that list needs a login, the Job logs in to
  auth-service as the first admin (Secret `auth-admin`, from `make auth-up`; mounted in the Job
  only, `optional: true`). If the login or people-service fails, or the Secret is missing,
  the classes are skipped and the Job still ends well. It never overwrites edits and can run on
  every upgrade. On a fresh install the classes appear after the next upgrade unless
  auth-service and people-service are already running.

## Configuration (environment variables)

| Variable                                  | Default                      | Meaning                                                                                                                  |
| ----------------------------------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `DATABASE_URL`                            | —                            | `postgresql+psycopg://schedule:<password>@postgres:5432/classes`, built by the chart from the Secret `postgres-schedule` |
| `PEOPLE_SERVICE_URL`                      | `http://people-service:8000` | where to check teachers                                                                                                  |
| `PEOPLE_TIMEOUT`                          | `2`                          | seconds to wait for people-service before answering `503`                                                                |
| `AUTH_SERVICE_URL`                        | `http://auth-service:8000`   | where the public key is fetched (`/.well-known/jwks.json`); set by the chart                                             |
| `AUTH_TIMEOUT`                            | `2`                          | seconds to wait for auth-service                                                                                         |
| `AUTH_ADMIN_EMAIL`, `AUTH_ADMIN_PASSWORD` | —                            | seed Job only, from Secret `auth-admin`                                                                                  |
| `PORT`                                    | `8000`                       | HTTP port                                                                                                                |

No password is in the repo or the image. The service starts even when PostgreSQL or
people-service is not reachable and recovers without a restart.

## Metrics

| Metric                    | Labels                      | Meaning                                                                      |
| ------------------------- | --------------------------- | ---------------------------------------------------------------------------- |
| `schedule_requests_total` | `method`, `route`, `status` | requests served; `route` is the pattern (`/classes/{id}`), never the real id |
| `schedule_up`             | —                           | `1` when the last database check worked                                      |

OpenTelemetry tracing is not part of this step; it comes with the later "Logs + traces" item.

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

- **Why check the teacher on write and not on read?** A people-service outage must not take
  the class list down. Reads only use our own database.
- **Why no foreign key on `teacher_id`?** The teacher is in the database `people`, and rule 2
  forbids sharing a schema. The check is an HTTP call instead.
- **Why `422` for an unknown teacher and `503` for an unreachable people-service?** The first
  is the caller's mistake and retrying will not help; the second is temporary and retrying may.
- **Why rooms and classes in one service?** They are edited together and a class cannot exist
  without a room. A second service would only add a network call.
- **Why no overlap check?** A timetable without clashes is the job of the later
  scheduling-service. Without it two classes can use one room at the same time.
- **Why login now?** `auth.py` (decision 019) is in this service since roadmap step 21 ([decision 024](../../docs/decisions/024-shared-jwt-check.md)):
  reads need any login, writes need `teacher` or `admin`; the service still has no
  Ingress.
- **Why forward the caller's token to people-service?** (step 21) The caller of every write is
  already a teacher or admin and may read teachers, so no service account or extra secret is
  needed. The seed Job, which has no caller, logs in as the first admin (Secret `auth-admin`).
- **Why PATCH only and not PUT?** Decision 017.

## Tests

`uv run pytest` in this folder. Vital paths only. The tests start a throwaway PostgreSQL in
Docker (as people-service) and apply the real Alembic migrations. people-service is **mocked**
(no cluster, no internet).

| Test                 | Checks                                                                                                                                                                            |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| create and read      | room and class: `201` with `Location`; `GET` returns the same; UUID ids, UTC timestamps                                                                                           |
| capacity             | `capacity` 0 or negative → `422`; and the database `CHECK` refuses it in direct SQL                                                                                               |
| time order, weekday  | `end_time` not after `start_time` or bad weekday → `422`; and the database `CHECK`s refuse them                                                                                   |
| teacher check        | unknown teacher → `422 unknown_teacher`; people-service down or slow → `503`; no class saved                                                                                      |
| room rules           | duplicate name (any case) → `409`; delete a room that a class uses → `409 room_in_use`                                                                                            |
| list and update      | `limit`, `offset`, `total`, filters; PATCH changes only the sent fields; changed teacher is checked again                                                                         |
| reads without people | `GET /classes` works while people-service is down                                                                                                                                 |
| error shape          | unknown id → `404`, bad JSON → `400`; all `application/problem+json`, no SQL text                                                                                                 |
| migrations, seed     | upgrade creates both tables, downgrade removes them; seed twice leaves the same rows                                                                                              |
| login check          | no / expired / forged token, other `alg`, wrong `aud` / `iss` / `kid` → `401`; student write → `403`; auth-service down → `503`; key cached; no refetch flood (as people-service) |
| token forwarding     | people-service gets the caller's token; a failing check logs no token                                                                                                             |
| seed login           | the seed logs in, then lists teachers with the token; wrong password, bad answer or missing Secret → classes skipped, Job ends well                                               |
| readiness            | `/ready` is `200` with the database and `503` when it is unreachable                                                                                                              |

`deploy/tests` also checks the chart (carbon-aware without placement fields, migration Job on
the platform node, only `postgres-schedule` is read, `ServiceMonitor` guard).

## Done when (tested locally before merge)

1. `make postgres-up`, then `make deploy SERVICE=schedule-service`: 2 pods `Ready`, migration Job
   completed, demo data present.
2. Through a port-forward: create, read, change and delete a room and a class; a class with a
   random `teacher_id` gives `422`.
3. **Region move** with the region-scheduler (as people-service): 0 failed requests.
4. **Outages:** delete `postgres-0` → `/ready` is `503`, no restarts, recovery without restart;
   scale people-service to 0 → class lists still work, creating a class gives `503`.
5. All tests pass; `ruff`, `prettier` and `helm lint` are clean; checked on Linux (macOS and
   Windows to be confirmed, CLAUDE.md portability rule).

## Trade-offs

- A `teacher` can change any class and room, not only their own; every student can read all
  classes (decision 024).
- The seed uses the `auth-admin` password; if the admin changes it in auth-service the classes
  are skipped silently (warning in the Job log).
- A teacher deleted in people-service leaves a dangling `teacher_id`; the UIs must handle it.
- Two classes may share a room at the same time (scheduling-service later).
- Creating or changing a class needs people-service to be up.
- Offset lists can skip or repeat rows while data changes (decision 017).
