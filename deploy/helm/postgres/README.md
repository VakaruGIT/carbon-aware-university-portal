# postgres (PostgreSQL chart)

Roadmap step 13. Decisions: [013 — one Postgres, one database per service](../../../docs/decisions/013-postgres-one-instance-db-per-service.md),
[015 — own chart on the official image](../../../docs/decisions/015-postgres-own-chart.md),
[007 — stateful components stay home](../../../docs/decisions/007-stateless-moves-stateful-home.md).
Spec: P5 in [spec.md](../../../docs/spec.md).

The database for the portal services (auth-service, people-service, schedule-service,
curriculum-service, attendance-service, anomaly-service). It is
**stateful, so it never moves**: it runs on the platform node and is not `carbon-aware`.

## What gets deployed (namespace `carbon-portal`)

| Kubernetes object | Name                              | What it does                                                                    |
| ----------------- | --------------------------------- | ------------------------------------------------------------------------------- |
| StatefulSet       | `postgres`                        | 1 pod, official `postgres:17-alpine` image (exact tag in `values.yaml`)         |
| PVC               | `data-postgres-0`                 | 2Gi on the k3s `local-path` class, created on the platform node                 |
| Service           | `postgres`                        | ClusterIP `postgres:5432`, in-cluster only — no Ingress, no NodePort            |
| Job (Helm hook)   | `postgres-init`                   | after every install / upgrade: creates missing roles and databases (idempotent) |
| Secrets           | `postgres-admin`, `postgres-<db>` | passwords; created by `make postgres-up`, **never in the repo** (rule 8)        |

Same namespace as the services on purpose: a Secret can only be read from its own
namespace, and each service must read its own database password.

## Databases

`values.yaml` lists the databases; name, role and Secret name follow the database name.

| Database     | Role         | Secret                | Used by            |
| ------------ | ------------ | --------------------- | ------------------ |
| `auth`       | `auth`       | `postgres-auth`       | auth-service       |
| `people`     | `people`     | `postgres-people`     | people-service     |
| `schedule`   | `schedule`   | `postgres-schedule`   | schedule-service   |
| `curriculum` | `curriculum` | `postgres-curriculum` | curriculum-service |
| `attendance` | `attendance` | `postgres-attendance` | attendance-service |
| `anomaly`    | `anomaly`    | `postgres-anomaly`    | anomaly-service    |

The init Job runs, for every name in the list (details in the script, tested):

1. create the role if missing, and **set its password from the Secret** (so a changed
   Secret is applied on the next upgrade);
2. create the database owned by that role if missing;
3. `REVOKE ALL ON DATABASE … FROM PUBLIC` — by default every role may connect to every
   database; this makes "each service owns its data" true inside Postgres, not only by
   convention (rule 2).

Adding a service later = add its name to `values.yaml` and run `make postgres-up`; the data
of the other databases is untouched.

## How a service connects (the contract)

A service chart reads its own Secret and builds the URL itself:

```yaml
env:
  - name: DB_PASSWORD
    valueFrom:
      secretKeyRef: { name: postgres-people, key: password }
  - name: DATABASE_URL
    value: postgresql+psycopg://people:$(DB_PASSWORD)@postgres:5432/people
```

- Host `postgres`, port `5432`, database = role = service name.
- The password goes into the URL as it is, so Secrets must hold URL-safe characters only.
  `make postgres-up` creates hex passwords; a Secret you create by hand must not contain `@`,
  `/`, `:` or `%`.
- The pod restarts occasionally (single replica): a service must not crash when the database is
  briefly gone. It connects on demand, answers `503` until the database is back, and recovers by
  itself (decision 018).

## Placement and behaviour

| Setting        | Value                                                                 | Why                                                                                               |
| -------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `nodeSelector` | `role=platform`                                                       | stateful components stay in the home region (decision 007)                                        |
| `carbon-aware` | not set                                                               | the region-scheduler must never move the database (rule 5)                                        |
| `replicas`     | `1`                                                                   | one instance (decision 013); a second replica would need replication                              |
| storage        | PVC `2Gi`, `local-path`                                               | data survives pod restarts and `helm uninstall postgres`                                          |
| probes         | `pg_isready` readiness and liveness                                   | traffic only to a database that accepts connections                                               |
| resources      | requests `100m` CPU / `128Mi`, limit `512Mi`                          | one small instance on a 16 GB laptop                                                              |
| security       | non-root user `70`, no privilege escalation, all capabilities dropped | least privilege                                                                                   |
| metrics        | none in this step                                                     | PostgreSQL has no `/metrics`; a `postgres_exporter` can come with the first service that needs it |

## Commands (Makefile)

| Command                                    | What it does                                                                                       |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| `make postgres-up`                         | create the Secrets that are missing (random passwords), `helm upgrade --install`, wait until ready |
| `helm uninstall postgres -n carbon-portal` | uninstall the release; the volume and the Secrets stay, so `make postgres-up` brings the data back |

Look inside (admin shell) and take a backup by hand:

```sh
kubectl -n carbon-portal exec -it postgres-0 -- psql -U postgres
kubectl -n carbon-portal exec postgres-0 -- pg_dump -U postgres people > people.sql
```

## Files

```
deploy/helm/postgres/
  Chart.yaml, values.yaml        image tag, databases list, storage size
  README.md                      this file
  templates/statefulset.yaml
  templates/service.yaml
  templates/init-job.yaml        hook Job + the SQL, built from the databases list
Makefile                         postgres-up
deploy/tests/test_postgres.py    tests below
```

## Why

- **Why our own chart, not Bitnami or an operator?** Decision 015.
- **Why a Job and not init scripts?** Init scripts only run on an empty volume, so adding
  a database later would need wiping the data. The Job can run again at any time.
- **Why one Secret per database?** A service chart references only its own Secret, so a
  service never has the other services' passwords in its environment.
- **Why create Secrets in the Makefile and not with Helm?** Helm would render the
  password into the release (stored in the cluster, visible in `helm get values` and in
  the chart's history); a Secret created by `kubectl` keeps it out of both. The Makefile
  passes the random value with `--from-literal` and reads Secrets with a `kubectl`
  template: no `/dev/stdin` path and no `base64` tool, which behave differently on Windows
  and macOS (CLAUDE.md portability rule). The cost is that the password is visible in the
  process list for a moment on the developer's own machine.
- **Why a database list in the Makefile and in `values.yaml`?** `make` cannot read YAML.
  A test fails if the two lists differ.
- **Why `local-path` and a 2Gi volume?** It is the k3s default (no new component), the
  data is a few hundred rows of students and classes, and decision 014 made the same
  choice for Prometheus.
- **Why no `ServiceMonitor` or exporter yet?** There is nothing to show on the
  dashboard from Postgres in this step; add one when a service needs it.

## Tests

Automated, in [`deploy/tests/`](../../tests/README.md), run by the existing CI job. They
never skip.

| Test                                   | Checks                                                                                                                                                                       |
| -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| placement (`test_charts.py`, extended) | every `StatefulSet` and `Job` is pinned to `role=platform` too, not only `Deployment`s (decision 007)                                                                        |
| no passwords in the repo               | `values.yaml` has no password key; the chart renders no `Secret` (rule 8)                                                                                                    |
| one Secret per database                | the init Job reads exactly `postgres-<db>` for each database plus `postgres-admin`; the server reads only `postgres-admin`                                                   |
| init script                            | for every database: role and database are created only if missing, and `REVOKE ALL … FROM PUBLIC` is there                                                                   |
| stateful, unprivileged                 | not `carbon-aware`; 2Gi volume; non-root, no privilege escalation, capabilities dropped                                                                                      |
| database names                         | plain lowercase names (they become role, Secret and variable names)                                                                                                          |
| Makefile (`test_makefile.py`)          | `POSTGRES_DBS` equals the `databases` list in `values.yaml`; the Makefile uses no Linux-only construct (`/dev/stdin`, `base64 -d`, `sed -i` …)                               |
| **isolation with Docker**              | a throwaway `postgres` container (same image tag as the chart) runs the real init script; each role connects to its own database and gets `permission denied` on every other |
| **re-run and password change**         | running the script again succeeds and applies a new password; the old one stops working                                                                                      |

The last two use a real PostgreSQL, because rule 2 ("each service owns its data") must
hold inside the database. They need Docker, no cluster. Logins go over the container's own
address and not `127.0.0.1`: the official image trusts loopback without a password, so
only other addresses (like the Service the services use) enforce it.

## Done when (tested locally before merge)

With `make cluster-up` done, then `make postgres-up`:

1. `postgres-0` is `Running` on the `platform` node; the PVC is `Bound`; the init Job
   completed.
2. `\l` shows `auth`, `people`, `schedule`, `curriculum`, each owned by the role of the same name.
3. **Isolation:** over the pod IP (not `127.0.0.1`, which is trusted), `people` with its own
   password reaches `people`, gets `permission denied for database "schedule"` on the others,
   and a wrong password or another role's password is rejected.
4. **Persistence:** create a table and a row in `people`, delete the pod
   (`kubectl delete pod postgres-0`), wait for `Running`: the row is still there.
5. `helm uninstall postgres -n carbon-portal` then `make postgres-up`: same row, passwords unchanged (the Secrets
   were reused).
6. A second `make postgres-up` changes nothing (idempotent).
7. `helm lint` passes and all `deploy/tests` pass.

## Trade-offs

- One instance and a node-local volume: if the platform node is lost, the data is lost;
  `make down` deletes it. Acceptable for the MVP (decision 013).
- No automatic backup; the one-line `pg_dump` above is the manual way.
- Major version upgrades (17 → 18) need a dump and restore.
- Passwords are random per cluster, so each team member has different ones; services
  always read them from the Secrets, never from a file.
