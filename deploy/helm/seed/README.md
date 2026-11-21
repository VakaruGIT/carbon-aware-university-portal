# seed

`make seed` is the **only source of test data** ([decisions 027](../../../docs/decisions/027-make-seed.md),
[030](../../../docs/decisions/030-one-seed.md)): the services start empty and carry no demo seed.
Every student and teacher has a different full name and the e-mail
`firstname.lastname@example.com`; seed admins are `admin.1@example.com` … `admin.3@example.com`.

| Data                 | Default | Created with                                                                                                                     |
| -------------------- | ------: | -------------------------------------------------------------------------------------------------------------------------------- |
| students             |     300 | people-service `POST /students` (10 groups)                                                                                      |
| teachers             |      30 | people-service `POST /teachers` (8 departments, from the subject they teach)                                                     |
| rooms                |      20 | schedule-service `POST /rooms`                                                                                                   |
| classes              |     120 | schedule-service `POST /classes`: 2 sessions of 180 min per course (decision 032), no clash for a room, a teacher or a programme |
| programmes           |      10 | curriculum-service: 5 bachelor (6 semesters, 180 ECTS), 5 master (4 semesters, 120 ECTS)                                         |
| subjects             |     300 | 6 per semester number, 5 ECTS each, codes like `BCS-1-03`                                                                        |
| semesters            |       1 | `Winter 2026/27`                                                                                                                 |
| courses              |      60 | the semester-number-1 subjects in Winter 2026/27; one teacher per subject name                                                   |
| programme enrolments |     300 | 40 per bachelor, 20 per master programme, semester number 1                                                                      |
| course enrolments    |   1 800 | every student in the 6 courses of their programme's semester number 1 (strict rule)                                              |
| logins               |     333 | auth-service `POST /users`: every student and teacher (linked by `person_id`) + 3 admins                                         |
| past sessions        |     720 | attendance-service `POST /history`: every class in the 6 full weeks before this one (decision 042)                               |

**Curriculum** (decision 031). 30 semester-1 subject names: 10 are taught in 3 programmes, 10 in
2, 10 in one (`FIRST_SEMESTER` in `files/seed.py`). Teacher _i_ teaches name _i_ in every programme
that has it and is in its department, so 10 teachers have 3 courses, 10 have 2 and 10 have 1.
Later semester numbers take names from a pool per programme (`Algorithms 2` …); they have no
courses yet.

**Weekly sessions** (decision 032). Slots 08:00–11:00, 11:30–14:30, 15:00–18:00, Monday to
Friday. Each course gets 2 sessions on different days; busiest teachers are placed first, each
session on the day where its programme has the fewest so far, then in the first free room. A
student has 12 sessions a week, 2 or 3 a day. schedule-service copies the teacher from the course
and refuses a clash with `409`.

**Past attendance** (decision 042), for the AI scan. Most students attend 80–95% (their own rate)
and check in 0–4 minutes late. Every 25th student (index 7, 32, 57 …) gets a planted pattern, in
turn: **fade-out** (95%, then 10% in the last 2 weeks), **weekday** (never on the weekday of their
first class), **streak** (misses every session of their first course in the last 2 weeks),
**late** (9–13 minutes late): 3 of each, 12 of 300. Draws are seeded by e-mail, date and start
time, so every run plans the same. `make seed` turns on `historyImport` of the attendance-service
chart before the Job and off after it (one rollout each; if that fails it says so, and
`make history-off` closes it); a second run sends nothing.

Everything goes **through the service APIs**, logged in as the first admin (rule 2: no script
writes into another service's database). A one-shot Job runs `files/seed.py` (Python standard
library only) on the plain `python:3.12-slim` image, from a ConfigMap; nothing is built.

## Use

```sh
make up        # the services must run
make seed      # about 1–2 min: 2 500 curriculum rows, 333 password hashes, one after the other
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
name, programme or subject code, semester name, subject + semester, student, student + course), so a second run adds nothing and fills gaps after a failed run. The last lines of the Job
log are printed:

```
summary:
  students  added: 300, already there: 0, failed: 0
  ...
```

Exit codes of the script: `0` all done, `1` some items failed (listed in the log), `2` stopped
(admin login failed, a list call failed, a setting is missing).

## Settings (`values.yaml`)

| Value                   | Default                 | Meaning                                                                                                       |
| ----------------------- | ----------------------- | ------------------------------------------------------------------------------------------------------------- |
| `counts.*`              | 300 / 30 / 3 / 20       | students, teachers, admins, rooms (classes: 2 per course)                                                     |
| `counts.historyWeeks`   | `6`                     | past weeks of attendance (decision 042); `0` = none                                                           |
| `counts.sessionMinutes` | `15`                    | must equal `sessionMinutes` of the attendance-service chart (a test checks it)                                |
| `services.*`            | `http://<service>:8000` | cluster addresses of auth, people, schedule, curriculum, attendance (not the gateway: `/users` is not public) |
| `secrets.admin`         | `auth-admin`            | first admin login (`make auth-secrets`)                                                                       |
| `secrets.seed`          | `seed-users`            | the one seed password (`make seed` creates it)                                                                |
| `resetPasswords`        | `false`                 | set by `SEED_PASSWORD=`: existing seed logins get the new password                                            |
| `deadlineSeconds`       | `900`                   | the Job never runs longer                                                                                     |

More users: `helm upgrade seed deploy/helm/seed -n carbon-portal --set counts.students=1000 ...`.
With fewer than 10 rooms the sessions do not fit (10 programmes at the same time): the seed stops before any write.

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
run, no duplicate e-mails, sessions never clash for a room, a teacher or a programme (2 per course, on different days), complete curricula with unique codes, 10 / 10 / 10
teachers with 3 / 2 / 1 courses, 40 / 20 students per programme, every course enrolment accepted
by the strict rule, `409` counts as "already there" and is not
retried, 720 past sessions inside the session time, the planted patterns stand out and normal
students attend 60–100%, the same history plan on every run, import off is reported and the rest
stays, a full run then a second run that sends nothing, wrong admin password stops before any
write, an expired token logs in again, the chart runs non-root on the platform node with both
Secrets and the ConfigMap holds the same script.

## Checked on

Windows 11 (Docker Desktop + Git Bash). Linux and macOS: untested.
