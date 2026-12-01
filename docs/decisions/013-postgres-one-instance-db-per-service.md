# 013. One Postgres container, one database per service

- Status: Accepted; the `classes` database is renamed `schedule` by [029](029-schedule-service.md)
- Date: 2026-10-20

## Context

people-service, class-service and auth-service need to store data. Rule 2 in
CLAUDE.md: each service owns its data. Options:

1. Postgres **inside each service's container** (app + DB in one container).
2. **One separate Postgres container** (own pod), with **one database per service**.
3. **One Postgres container per service.**

## Decision

Option 2: one PostgreSQL instance running in **its own container** (a StatefulSet
installed with Helm, with a persistent volume), in the home region on the platform
node. Each service gets **its own database and its own user**:

| Service        | Database  | User      | Can access     |
| -------------- | --------- | --------- | -------------- |
| auth-service   | `auth`    | `auth`    | only `auth`    |
| people-service | `people`  | `people`  | only `people`  |
| class-service  | `classes` | `classes` | only `classes` |

Passwords come from Kubernetes Secrets. No service reads another service's database —
it calls that service's REST API instead.

## Why

- **Not option 1:** a container should run one process. A database inside the app
  container loses its data when the pod restarts, cannot be backed up separately, and
  would be copied with every app replica. It would also be moved when the
  region-scheduler moves the app — against decision 007 (stateful stays home).
- **Option 2 over 3:** one Postgres uses about 100–200 MB RAM; three would triple that
  on a laptop for no real gain at our size. Separate databases + separate users still
  give each service its own data, enforced by Postgres permissions.
- Splitting into one instance per service later is easy: the data is already
  separated by database, so it can be moved with `pg_dump`/`pg_restore`.

## Trade-offs

- One instance = one point of failure for all services. Acceptable for an MVP; a
  production setup would use a managed or replicated Postgres.
- Services share CPU/IO of the instance; a heavy query in one can slow another.
