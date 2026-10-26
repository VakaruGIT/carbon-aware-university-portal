# 018. Data access: SQLAlchemy 2, psycopg 3, Alembic; tests on a real PostgreSQL

- Status: Accepted
- Date: 2026-10-26

## Context

people-service is the first portal service with a database (class-service and
auth-service follow). Decision 013 gives each service its own PostgreSQL database and
user. Still open: how Python code talks to it, how the tables are created and changed, and
how tests get a database. CLAUDE.md asks for a decision before any new tool.

## Decision

| Need                | Choice                                                                                                                                         |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Data access         | **SQLAlchemy 2.0**, ORM with typed `Mapped[...]` columns, **synchronous** sessions.                                                            |
| Driver              | **psycopg 3** (`psycopg[binary]`), URL `postgresql+psycopg://…`.                                                                               |
| Schema changes      | **Alembic** migrations in `services/<name>/migrations/`. Applied by a **Helm hook Job** before the new pods start, not by the app at start-up. |
| Request validation  | pydantic (already part of FastAPI); e-mail addresses with `pydantic[email]` (`email-validator`).                                               |
| Tests               | Against a **real PostgreSQL in Docker** (same image tag as `deploy/helm/postgres`), with the Alembic migrations applied. No SQLite.            |
| Connection settings | One variable, `DATABASE_URL`, built by the service chart from its own Secret (contract in the Postgres chart README).                          |

Rules that follow:

- **Migrations are additive while the service runs.** The Job runs before the new
  pods, so old pods briefly run against the new schema. Add columns and tables in one
  release; remove or rename in a later one.
- **Each service has its own migration history** and its own `alembic_version` table,
  inside its own database (rule 2).
- A database outage must not crash the service. Connections are made on demand, so the
  service starts without a database, answers `503` until it is back, and then recovers
  by itself (as the Postgres chart README requires).

## Why

- **SQLAlchemy, not raw SQL.** Three services will have the same CRUD plumbing; the ORM
  with typed models gives mapping, transactions and constraint errors in one tool most
  Python developers know. Raw SQL means writing and testing that plumbing three times.
- **Not SQLModel.** It is a thin layer over SQLAlchemy and pydantic, but it is younger,
  has typing quirks, and hides the SQLAlchemy 2 API we would end up learning anyway.
- **Not Django ORM or an async ORM (Tortoise …).** Django is a whole framework next to
  FastAPI. Async ORMs add a second style of code for no benefit at our load.
- **Sync, not async.** FastAPI runs normal `def` endpoints in a thread pool, which is more
  than enough for a university portal, and sync sessions are simpler to write, to test and
  to read. Revisit for a service with high concurrency (sensor events), with a new
  decision for that service only.
- **psycopg 3, not psycopg2 or asyncpg.** psycopg 3 is the maintained successor, its
  binary wheels install the same way on Linux, macOS and Windows (CLAUDE.md portability
  rule), and it works with sync SQLAlchemy. psycopg2 is in maintenance; asyncpg needs the
  async stack.
- **Alembic.** It is SQLAlchemy's own migration tool, so models and migrations come from
  one project. The history in git shows how each table changed.
- **Hook Job, not "migrate at start-up".** The carbon-aware services run more than one
  replica; if every pod migrates at start they race. A Job runs once per release and, if
  it fails, Helm stops the rollout before any new pod starts.
- **Real PostgreSQL in tests, not SQLite.** Our rules depend on PostgreSQL itself:
  `uuid` ids with `gen_random_uuid()` (decision 017), a unique index on `lower(email)`,
  `timestamptz`. SQLite behaves differently on all three, so its tests would pass where the
  real database fails. We already start a throwaway PostgreSQL in Docker for the
  isolation test of decision 015; Docker is required for the project anyway (k3d).

## Trade-offs

- Running tests needs Docker, and the first run pulls the PostgreSQL image. Tests take a
  few seconds longer than with an in-memory database.
- Sync sessions block a thread per request; the pool is 40 threads by default. Fine here.
- An ORM can hide slow queries. Services this small do not have that problem; look at the
  SQL the day one does.
- "Additive migrations only" needs discipline and review; no tool enforces it.
