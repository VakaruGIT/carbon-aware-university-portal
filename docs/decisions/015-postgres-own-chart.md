# 015. PostgreSQL: our own small chart on the official image

- Status: Accepted; every later service got its database the same way: today `auth`, `people`,
  `schedule`, `curriculum`, `attendance`, `anomaly`
- Date: 2026-10-26

## Context

Decision 013 says: one PostgreSQL instance in its own container, installed with Helm,
one database and one user per service. Decision 004 says third-party components use
"official charts". PostgreSQL has no chart from the PostgreSQL project itself, so a
choice is needed: which chart, and how the three databases get created.

## Decision

- **Chart:** our own chart `deploy/helm/postgres/` (a StatefulSet, a Service, a
  PersistentVolumeClaim, an init Job) running the **official `postgres` image**
  (`postgres:17-alpine`, exact tag pinned in `values.yaml`).
- **Namespace:** `carbon-portal`, next to the services, because Kubernetes Secrets are
  namespace-scoped and each service must read its own database password.
- **Databases and users** are listed in `values.yaml` (`auth`, `people`, `classes`). A
  Helm hook Job creates what is missing every time the chart is installed or upgraded:
  role, database, and an access rule that lets **only that role** connect to that
  database. The Job is idempotent, so adding a service later means adding one name.
- **Passwords** are never in the repo or in `values.yaml`: one Secret per database
  (`postgres-<db>`) and one for the admin (`postgres-admin`), created with random values
  by `make postgres-up` if missing.

## Why

- **Not the Bitnami chart.** It is the usual choice, but in August 2025 Bitnami moved
  its versioned images to a "legacy" repository where they are no longer updated, and
  announced they would leave the free catalogue ([GitLab chart
  issue](https://gitlab.com/gitlab-org/charts/gitlab/-/issues/6089), [Bitnami charts
  issue](https://github.com/bitnami/charts/issues/36215)). A new project should not start
  on a frozen image or a chart whose default image location changed.
- **Not an operator (CloudNativePG, Zalando).** An operator adds CRDs and a controller to
  give high availability and backups. We run one instance on a laptop (decision 013);
  that is a lot of new moving parts for no gain.
- **Own chart, official image.** About 100 lines, nothing hidden, the image is maintained
  by the PostgreSQL project, and we already write charts of this size (decision 004).
- **Why a hook Job and not `/docker-entrypoint-initdb.d`.** Init scripts run only when the
  data directory is empty. Adding `classes` after the volume exists would mean wiping the
  data. The Job can run again at any time.
- **Why the access rule is explicit.** In PostgreSQL every role may connect to every
  database by default (`PUBLIC` has `CONNECT`). Without removing that, "each service
  owns its data" (rule 2) would hold only by convention, not in the database.

## Trade-offs

- We maintain the chart ourselves (small). Upgrading across major versions (17 → 18)
  needs a dump and restore; we do not automate it.
- One instance, one node-local volume, no backups, no high availability — as in 013.
- A password change means deleting the Secret and running `make postgres-up` again; the
  Job sets the new password on the role.
