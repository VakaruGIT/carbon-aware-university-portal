# seed

`make seed` is the **only source of test data** ([decisions 027](../../../docs/decisions/027-make-seed.md),
[030](../../../docs/decisions/030-one-seed.md)): the services start empty and carry no demo seed.
Every student and teacher has a different full name and the e-mail
`firstname.lastname@example.com`; seed admins are `admin.1@example.com` … `admin.3@example.com`.

| Data     | Default | Created with                                                                             |
| -------- | ------: | ---------------------------------------------------------------------------------------- |
| students |     300 | people-service `POST /students` (10 groups)                                              |
| teachers |      30 | people-service `POST /teachers` (6 departments)                                          |
| rooms    |      20 | schedule-service `POST /rooms`                                                           |
| classes  |      60 | schedule-service `POST /classes`, never two in a room or for a teacher at once           |
| logins   |     333 | auth-service `POST /users`: every student and teacher (linked by `person_id`) + 3 admins |

Everything goes **through the service APIs**, logged in as the first admin (rule 2: no script
writes into another service's database). A one-shot Job runs `files/seed.py` (Python standard
library only) on the plain `python:3.12-slim` image, from a ConfigMap; nothing is built.

## Use

```sh
make up        # the services must run
make seed      # about 40 s: 333 password hashes, one after the other
make passwords # the seed password (Secret seed-users)
```

**Your own password** ([decision 028](../../../docs/decisions/028-seed-password-choice.md)):

```sh
make seed SEED_PASSWORD=adminadmin   # at least 10 characters (auth-service rule)
```

This replaces the Secret `seed-users` and gives the new password to every existing
`@example.com` login too (one `PATCH /users/{id}` each, about 40 s; the summary counts them as
`updated`). The **first admin** (`admin@example.com`) gets it as well, last, and `make seed` then
updates the Secret `auth-admin` (decision 030). Without `SEED_PASSWORD` no password changes.

Log in with that password, e.g. in the Student UI `ioana.moldovan@example.com`, in the Teacher UI
`tudor.dinu@example.com` (the full list: `GET /api/people/students` or `/teachers` as admin), or
`admin@example.com`.

`make seed` can run again: what exists already is skipped (matched by e-mail, room name, class
name), so a second run adds nothing and fills gaps after a failed run. The last lines of the Job
log are printed:

```
summary:
  students  added: 300, already there: 0, failed: 0
  ...
```

Exit codes of the script: `0` all done, `1` some items failed (listed in the log), `2` stopped
(admin login failed, a list call failed, a setting is missing).

## Settings (`values.yaml`)

| Value             | Default                 | Meaning                                                            |
| ----------------- | ----------------------- | ------------------------------------------------------------------ |
| `counts.*`        | 300 / 30 / 3 / 20 / 60  | students, teachers, admins, rooms, classes                         |
| `services.*`      | `http://<service>:8000` | cluster addresses (not the gateway: `/users` is not public)        |
| `secrets.admin`   | `auth-admin`            | first admin login (`make auth-secrets`)                            |
| `secrets.seed`    | `seed-users`            | the one seed password (`make seed` creates it)                     |
| `resetPasswords`  | `false`                 | set by `SEED_PASSWORD=`: existing seed logins get the new password |
| `deadlineSeconds` | `900`                   | the Job never runs longer                                          |

More users: `helm upgrade seed deploy/helm/seed -n carbon-portal --set counts.students=1000 ...`.
Classes must fit: `classes ≤ rooms × 20` weekly slots.

## Why

- **Why a Job and not a script on the PC?** `POST /users` and the service names exist only inside
  the cluster; a host script would need port-forwards, which work differently on Windows, macOS
  and Linux.
- **Why one login after the other?** Every login is an argon2 hash of 64 MiB in auth-service;
  parallel creates got a pod killed for memory (decision 025 live test).
- **Why not in `make up`?** `make up` keeps the small demo data of the service Jobs; the crowd is
  a choice.
- **Why not `admin`?** auth-service refuses passwords under 10 characters for everyone; that rule
  stays (decision 028).
- **Why one password?** A local test cluster with hundreds of accounts: one password from
  `make passwords` is all anyone needs. Never run `make seed` on a shared cluster.

## Tests

`deploy/tests/test_seed.py` (no cluster, the three services faked in memory): same data on every
run, no duplicate e-mails, classes never overlap, `409` counts as "already there" and is not
retried, a full run then a second run that sends nothing, wrong admin password stops before any
write, an expired token logs in again, the chart runs non-root on the platform node with both
Secrets and the ConfigMap holds the same script.

## Checked on

Windows 11 (Docker Desktop + Git Bash). Linux and macOS: untested.
