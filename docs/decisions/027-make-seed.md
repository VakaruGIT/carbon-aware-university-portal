# 027. `make seed`: many test users through the service APIs

- Status: Accepted; the password part is replaced by [028](028-seed-password-choice.md), the test data by [030](030-one-seed.md) and [032](032-schedule-on-courses.md)
- Date: 2026-11-03

## Context

The portal has three UIs-to-be and three APIs, but almost no data to try them with:

- people-service and class-service seed a few rows in their Helm migration Jobs (6 students,
  3 teachers, 4 rooms, 5 classes; decisions 021, 024);
- auth-service has **one** login, the first admin (Secret `auth-admin`, decision 019). Nobody can
  log in to the Teacher or Student UI until an admin creates a user by hand in Swagger, with the
  id of a person copied from people-service;
- a demo, a load test or a region move with real traffic needs many accounts of every role.

Rule 2: each service owns its data, so no script may write to another service's database.

## Decision

**`make seed` runs a one-shot Kubernetes Job that creates many test users through the public
service APIs, as the first admin.** It can run again: it only adds what is missing.

- **What it creates** (numbers are chart values):

  | Data              | Count | Where (API)                                 |
  | ----------------- | ----: | ------------------------------------------- |
  | students          |   300 | people-service `POST /students`, 10 groups  |
  | teachers          |    30 | people-service `POST /teachers`, 6 depts    |
  | rooms             |    20 | class-service `POST /rooms`                 |
  | classes           |    60 | class-service `POST /classes`, no overlaps  |
  | logins (one each) |   333 | auth-service `POST /users`: 300 student, 30 |
  |                   |       | teacher (linked by `person_id`), 3 admin    |

  Names come from fixed first-name and last-name lists, so every run makes the same people:
  `ana.popescu.7@seed.example`. The domain `seed.example` keeps seed data apart from the demo rows
  of the existing Jobs (`@example.org`) and from real addresses (`.example` is reserved).

- **One password for all seed logins**, random, made once by `make seed` into a Secret
  `seed-users` (like `auth-admin`), and printed by `make passwords`. No password in the repo.
- **Idempotent:** a `409` (e-mail exists) counts as "already there". People and logins are matched
  by e-mail, rooms and classes by name. A second run adds nothing and ends well.
- **How it runs:** a chart `deploy/helm/seed/` with a Job and a ConfigMap holding one Python
  script (standard library only, `urllib`), on the pinned `python:3.12-slim` image, non-root, on
  the platform node. It logs in as the first admin (Secret `auth-admin`) and calls the services
  by their cluster names (`http://people-service:8000`, …), not through the gateway, because
  `POST /users` is not public (decision 025). `make seed` installs the chart and waits for the
  Job; the Job's log prints a summary (`added`, `already there`, `failed` per kind).
- **Slow on purpose:** logins are created one after the other. Each one costs auth-service an
  argon2 hash (64 MiB); parallel creates got a pod killed for memory in the decision 025 live test.
  The 333 logins took about 40 s on a dev laptop; the Job has a 15 min deadline.
- **Not part of `make up`.** Seeding is a choice: `make up` keeps a clean cluster with the small
  demo data; `make seed` adds the crowd.
- **Vital tests** (pytest, no cluster): the generated data is the same on every run and has no
  duplicate e-mails; classes never overlap in a room or for a teacher; a `409` is counted as
  existing and not retried; the script stops early with a clear message if the admin login fails;
  the chart runs as non-root on the platform node and reads both Secrets.

## Why

- **Through the APIs, not straight into the databases.** Rule 2. It also tests the real paths
  (validation, role checks, the teacher check of class-service) and needs no knowledge of any
  table.
- **A Job in the cluster, not a script on the PC.** `POST /users` and the service names are only
  reachable inside the cluster. A host script would need port-forwards, which break differently
  on Windows, macOS and Linux (CLAUDE.md portability rule). The Job is the same everywhere.
- **Standard library only.** The script is copied into a ConfigMap and runs on the plain Python
  image: no image to build, no `pip install` at start.
- **Separate from the service seed Jobs.** Those keep a few readable demo rows on every upgrade
  and stay unchanged. Logins cross three services, which no single service's Job may do.
- **One shared password.** The UIs are tried with many accounts; one password from
  `make passwords` is enough for a local test cluster. Per-user passwords would need a list nobody
  reads.

## Trade-offs

- Seed data stays until the cluster is deleted (`make down`); there is no "unseed". Rows are
  easy to spot by the `seed.example` domain.
- The Job depends on all three services being up; a failed call is counted and reported, and a
  second `make seed` fills the gaps.
- Everyone who can read the Secret `seed-users` can log in as any seed user, admins included.
  Acceptable on a PC-only cluster; never run `make seed` on a shared cluster.
- 333 argon2 hashes make `make seed` take about 40 s, longer on a slower PC.
