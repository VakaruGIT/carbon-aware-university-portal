# people-service

Roadmap step 15. Decisions: [013 — database per service](../../docs/decisions/013-postgres-one-instance-db-per-service.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[018 — SQLAlchemy, psycopg, Alembic](../../docs/decisions/018-data-access-sqlalchemy-alembic.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md).
Spec: P2 in [spec.md](../../docs/spec.md). Database: [postgres chart](../../deploy/helm/postgres/README.md).

Stores **students and teachers** of the university and serves them over REST. Other
services refer to a person by id and ask this service about them (schedule-service checks a
teacher before it creates a class). It is the first portal service, so it also sets the
pattern for the next ones: layout, errors, tests, chart.

Stateless, so it is **carbon-aware** and the region-scheduler moves it between regions; its
data lives in PostgreSQL on the platform node (database `people`, role `people`).

## API

Follows decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors,
`limit` / `offset` lists.

| Method           | Path                          | What it does                                                                                | Success            |
| ---------------- | ----------------------------- | ------------------------------------------------------------------------------------------- | ------------------ |
| `GET`            | `/students`                   | list; filters `?group=`, `?id=` (repeat it, at most 50; decision 041); `?limit=50&offset=0` | `200`              |
| `POST`           | `/students`                   | create                                                                                      | `201` + `Location` |
| `GET`            | `/students/{id}`              | read one                                                                                    | `200`              |
| `PATCH`          | `/students/{id}`              | change the fields that are sent                                                             | `200`              |
| `DELETE`         | `/students/{id}`              | delete                                                                                      | `204`              |
| `GET` … `DELETE` | `/teachers`, `/teachers/{id}` | the same five calls; filters `?department=`, `?id=` (repeat it, at most 50; decision 035)   | as above           |
| `GET`            | `/health`                     | the process is alive — Kubernetes liveness                                                  | `200`              |
| `GET`            | `/ready`                      | the database answers — Kubernetes readiness                                                 | `200` / `503`      |
| `GET`            | `/metrics`                    | Prometheus metrics                                                                          | `200`              |

Student:

```json
{
  "id": "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f",
  "name": "Ana Popescu",
  "email": "ana.popescu@example.com",
  "group": "A1",
  "created_at": "2026-10-26T18:30:00Z",
  "updated_at": "2026-10-26T18:30:00Z"
}
```

Teacher: the same, with `department` instead of `group`.

Timestamps are ISO 8601 in UTC with `Z`; fractional seconds are included when the database
stores them (`2026-10-26T18:30:00.123456Z`), which keeps `updated_at` moving on quick edits.

| Field                            | Rules                                                                                          |
| -------------------------------- | ---------------------------------------------------------------------------------------------- |
| `name`                           | required, 1–200 characters after trimming                                                      |
| `email`                          | required, valid address, stored in **lower case**, unique within the table (`409 email_taken`) |
| `group`                          | students, required, 1–50 characters (`"A1"`, `"B2"`)                                           |
| `department`                     | teachers, required, 1–100 characters                                                           |
| `id`, `created_at`, `updated_at` | set by the service; never accepted from the client                                             |

Errors (examples; the full list is in decision 017):

| Case                                                        | Status | `type`                             |
| ----------------------------------------------------------- | ------ | ---------------------------------- |
| unknown id                                                  | `404`  | `not_found`                        |
| id is not a UUID, bad e-mail, empty name, `limit` above 200 | `422`  | `validation_error` (with `errors`) |
| body is not valid JSON                                      | `400`  | `malformed_request`                |
| e-mail already used                                         | `409`  | `email_taken`                      |
| database not reachable (`/ready`, any call)                 | `503`  | `service_unavailable`              |

No response ever contains SQL or driver text.

**Login (roadmap step 21, [decision 024](../../docs/decisions/024-shared-jwt-check.md)).**
Every route except `/health`, `/ready` and `/metrics` needs
`Authorization: Bearer <access token>` from auth-service, checked by `app/auth.py`:

| Call                      | `student` | `teacher` | `admin` |
| ------------------------- | --------- | --------- | ------- |
| `GET` (list, read)        | yes       | yes       | yes     |
| `POST`, `PATCH`, `DELETE` | `403`     | `403`     | yes     |

Students and teachers are written by admins only ([decision 050](../../docs/decisions/050-teachers-write-own-classes.md)).

**Students read only their own record ([decision 036](../../docs/decisions/036-students-read-own-data.md)).**
For role `student`, the token's `person_id` is the own id:

| Call                      | `student`                                                                  |
| ------------------------- | -------------------------------------------------------------------------- |
| `GET /students/{id}`      | own id → `200`; any other id → `403`, checked before the database is read  |
| `GET /students`           | only the own row (`total` 1, or 0 without `person_id`), whatever `?group=` |
| `GET /teachers`, `…/{id}` | unchanged: teachers are not personal student data                          |

Teacher and admin read every student as before. Helpers `check_own_student` and
`own_student_filter` in `app/auth.py`.

No or a bad token → `401 unauthorized`; a valid token with the wrong role → `403 forbidden`;
no public key fetchable (auth-service down at start, or a token with a new key while it is down) → `503`. `/docs` shows an
**Authorize** button (paste an access token).

## Data

Two tables in the database `people`; no foreign keys between them.

| Table      | Columns                                                                                                                                    |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `students` | `id uuid` PK default `gen_random_uuid()`, `name`, `email` (unique ignoring case), `group_name`, `created_at`, `updated_at` (`timestamptz`) |
| `teachers` | `id uuid` PK default `gen_random_uuid()`, `name`, `email` (unique ignoring case), `department`, `created_at`, `updated_at`                 |

`group` is the name in the API; the column is `group_name` because `group` is an SQL
keyword. `updated_at` is set by the service on every change, using the database clock (`now()`); there is
no trigger, so a hand-written `UPDATE` in psql does not move it. The unique rule is a unique index
on `lower(email)`, so `A@x.org` next to `a@x.org` is refused for every writer, not only the API.

Other services keep only the **id** of a person and never read these tables (rule 2).
Deleting a teacher does not know about classes: schedule-service must handle a `teacher_id`
that no longer exists (it asks `GET /teachers/{id}` and gets `404`).

## Migrations and test data

- Schema: Alembic, `migrations/`. The first migration creates both tables.
- A Helm **hook Job** (`pre-install`, `pre-upgrade`) runs `alembic upgrade head` before the
  new pods start. If it fails, Helm stops the release and the old pods keep running.
  Migrations must be additive while the service runs (decision 018). One exception is recorded
  in `0002_email_unique_ignoring_case.py`: it re-creates the unique e-mail index, because the old
  index was case-sensitive.
- No demo data: the service starts empty. Test data comes only from `make seed`
  ([decision 030](../../docs/decisions/030-one-seed.md)), through this API.

## Configuration (environment variables)

| Variable                      | Default                    | Meaning                                                                                                             |
| ----------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`                | —                          | `postgresql+psycopg://people:<password>@postgres:5432/people`, built by the chart from the Secret `postgres-people` |
| `PORT`                        | `8000`                     | HTTP port                                                                                                           |
| `AUTH_SERVICE_URL`            | `http://auth-service:8000` | where the public key is fetched (`/.well-known/jwks.json`); set by the chart                                        |
| `AUTH_TIMEOUT`                | `2`                        | seconds to wait for auth-service                                                                                    |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | — (tracing off)            | OTLP/HTTP endpoint of Tempo; set by the chart (decision 049)                                                        |
| `NODE_NAME`                   | —                          | node name from the Downward API, a span attribute (decision 049)                                                    |

No password is in the repo or the image. The service starts even when PostgreSQL is not
reachable: it connects on demand, `/ready` and data calls answer `503` until the database is
back, and it recovers without a restart.

## Metrics

| Metric                  | Labels                      | Meaning                                                                               |
| ----------------------- | --------------------------- | ------------------------------------------------------------------------------------- |
| `people_requests_total` | `method`, `route`, `status` | requests served; `route` is the pattern (`/students/{student_id}`), never the real id |
| `people_up`             | —                           | `1` when the last database check worked                                               |

## Kubernetes (chart `deploy/helm/people-service/`)

| Setting                    | Value                                                     | Why                                                                   |
| -------------------------- | --------------------------------------------------------- | --------------------------------------------------------------------- |
| label                      | `carbon-aware: "true"` on the Deployment                  | the region-scheduler may move it (stateless)                          |
| `affinity`, `nodeSelector` | **not set**                                               | the scheduler owns placement (rule 6)                                 |
| `replicas`                 | `2`                                                       | one pod can move while the other serves → zero downtime               |
| update strategy            | `RollingUpdate`, `maxUnavailable: 0`, `preStop` sleep 5 s | as the demo service: no failed requests during a region move          |
| probes                     | readiness `GET /ready`, liveness `GET /health`            | a pod without a database gets no traffic, but is not restarted for it |
| database                   | `DATABASE_URL` from Secret `postgres-people` only         | the service never sees other services' passwords                      |
| Service                    | ClusterIP `people-service:8000`, no Ingress               | in-cluster only; the gateway (roadmap 16) comes later                 |
| `ServiceMonitor`           | `/metrics`, port `http`                                   | Prometheus (step 8)                                                   |
| migration Job              | hook, pinned to `role=platform`, same image               | runs once per release; nothing but the database is needed             |
| security                   | non-root, read-only filesystem, no capabilities           | as the other services                                                 |
| resources                  | requests `50m` CPU / `96Mi`, limit `256Mi`                | small; also feed the energy estimate (decision 008)                   |

Needs `make postgres-up` first (the Secret `postgres-people` and the database).

```sh
make postgres-up
make deploy SERVICE=people-service     # builds the image, loads it into k3d, installs the chart
kubectl -n carbon-portal port-forward svc/people-service 8001:8000   # then http://localhost:8001/docs
```

## Code layout

```
services/people-service/
  pyproject.toml, uv.lock, Dockerfile, .dockerignore, alembic.ini
  app/
    main.py        FastAPI app, routers, /health /ready /metrics
    config.py      reads DATABASE_URL and PORT
    db.py          engine and session; connects on demand
    models.py      Student, Teacher (SQLAlchemy)
    schemas.py     request and response models (pydantic)
    students.py    the five student routes
    teachers.py    the five teacher routes
    auth.py        checks the login token, `require_login` / `ADMINS` (decisions 024, 050)
    errors.py      problem+json handlers (decision 017)
    metrics.py     Prometheus metrics
  migrations/      Alembic: env.py, versions/0001_students_teachers.py, 0002_email_unique_ignoring_case.py
  tests/
deploy/helm/people-service/   chart: Deployment, Service, ServiceMonitor, migration Job
```

## Why

- **Why two tables, not one `people` table?** Students and teachers have different
  attributes (group, department) and different callers. A shared table would need nullable
  columns or a `type` column and checks around it. The ids are UUIDs, so they never clash
  across the two tables.
- **Why is the e-mail unique per table, not across both?** Nothing in the portal needs a
  person to be both, and auth-service will link a user to one id of one kind. A rule across
  tables would need a cross-table constraint for a case that does not exist.
- **Why store e-mails in lower case?** `Ana@x.org` and `ana@x.org` are the same mailbox.
  Normalising on write keeps responses consistent, and a unique index on `lower(email)` makes the
  database refuse the same mailbox in another case even from a script or a psql session.
- **Why `/ready` besides `/health`?** If liveness checked the database, a database outage
  would restart every pod and make recovery slower. Readiness only stops traffic.
- **Why a hook Job for migrations and not at start-up?** Two replicas would race to migrate;
  see decision 018.
- **Why admin-only writes?** Decision 050: students and teachers are people records of the
  university; only an admin changes them. Reads follow decision 036.
- **Why PATCH only and not PUT?** Decision 017.

## Tests

`uv run pytest` in this folder. Vital paths only. The tests start a throwaway PostgreSQL in
Docker (same image tag as the Postgres chart) and apply the real Alembic migrations to
it, so they check the schema too. No cluster, no internet beyond pulling the image.

| Test                       | Checks                                                                                                                                                                                                             |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| create and read            | `201` with `Location`; the body has a UUID id and UTC timestamps; `GET` returns the same                                                                                                                           |
| unique e-mail              | the same address, also in another case, gives `409 email_taken`; same for teachers                                                                                                                                 |
| unique in the database     | `A@x` next to `a@x` is refused by PostgreSQL itself (direct SQL), in both tables                                                                                                                                   |
| error shape                | unknown id → `404`; malformed id, bad e-mail, empty name, `limit=500` → `422` with `errors`; all `application/problem+json`; no SQL text in any body                                                               |
| bad JSON, unexpected error | malformed JSON → `400 malformed_request`; an unexpected exception → `500 internal_error` with no exception text, and counted in the metrics                                                                        |
| list                       | `limit`, `offset`, `total`; filter `?group=`; stable order                                                                                                                                                         |
| partial update             | only the sent fields change; `updated_at` moves; a taken e-mail gives `409`                                                                                                                                        |
| delete                     | `204`, then `404`                                                                                                                                                                                                  |
| migrations                 | upgrade from an empty database creates both tables; downgrade removes them                                                                                                                                         |
| login check                | no / expired / forged token, other `alg`, wrong `aud` / `iss` / `kid` → `401`; student and teacher write → `403`; admin writes; auth-service down → `503` and recovery; key cached; no refetch flood; key rotation |
| own data (036)             | student reads own record `200`, another id `403` (also unknown); list has only the own row, also with `?group=`; no `person_id` → `403` / empty list; teacher and admin read all; teachers readable for a student  |
| readiness                  | `/ready` is `200` with the database and `503 service_unavailable` when it is unreachable                                                                                                                           |

`deploy/tests` also checks the chart: carbon-aware without placement fields, migration Job on the
platform node, the service reads only `postgres-people`, and the `ServiceMonitor` guard.

## Done when (tested locally before merge)

1. `make postgres-up`, then `make deploy SERVICE=people-service`: 2 pods `Ready`, the
   migration Job completed; after `make seed`, `GET /students` returns 300.
2. Through a port-forward: create, read, change and delete a student and a teacher; a
   duplicate e-mail gives `409`.
3. **Region move:** with `make deploy SERVICE=region-scheduler HELM_ARGS="-f deploy/helm/region-scheduler/values-demo.yaml"`
   running, a `POST /override` in carbon-service moves the pods to another region; a request
   loop against the service shows no failed request, and the data is still reachable (the
   database stays on the platform node).
4. **Database outage:** delete `postgres-0`; `/ready` turns `503`, pods are not restarted,
   and everything works again when Postgres is back.
5. `make deploy SERVICE=people-service` a second time keeps the region and the data.
6. All tests pass; `ruff`, `prettier` and `helm lint` are clean on Linux, macOS and
   Windows (CLAUDE.md portability rule).

## Trade-offs

- Writes need an admin token (decision 050); the service has no Ingress and is reached only
  through the gateway.
- Deleting a person that other services still refer to leaves their ids dangling; each
  service handles a `404` from this one.
- Offset lists can skip or repeat rows while data changes (decision 017).
- Cross-region latency: a moved pod talks to PostgreSQL on the platform node. Tiny at our
  size (decision 007).
