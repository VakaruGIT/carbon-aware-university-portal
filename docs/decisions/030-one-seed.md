# 030. One seed for the whole app, unique names, `@example.com`

- Status: Accepted; two classes per course (120 classes) by [032](032-schedule-on-courses.md)
- Date: 2026-11-04
- Replaces the demo seeds of [decision 021](021-class-service.md) (class-service) and of the
  people-service README, and the data part of [decision 027](027-make-seed.md). The password rule
  of [decision 028](028-seed-password-choice.md) stays and is extended to the first admin.

## Context

Test data comes from three places today:

- the migration Job of people-service adds 6 students and 3 teachers (`@example.org`);
- the migration Job of class-service adds 4 rooms and 5 classes, logging in as the first admin to
  find the teachers;
- `make seed` (decisions 027, 028) adds 300 students, 30 teachers, 20 rooms, 60 classes and 333
  logins (`@seed.example`), with names that repeat (`ana.popescu.1`, `ana.popescu.26`, …).

Three seeds mean three formats, two e-mail domains, data that depends on deploy order, and code
in the services that only exists for demos. The first admin (`admin@uni.example`) has a
different, random password from everyone else.

## Decision

**`make seed` is the only source of test data.** The services start empty.

- **Removed:** `app/seed.py`, its tests and the `seed` chart values of people-service and
  schedule-service (decision 029). Their migration Jobs only run `alembic upgrade head`. The
  schedule-service Job no longer needs the `auth-admin` Secret.
- **One script:** `deploy/helm/seed/files/seed.py`, run by `make seed`, through the service APIs
  as before (rule 2). Later data (programmes, courses, enrolments) is added to the same script.
- **Unique names, one domain:** every student and teacher has a different full name; the e-mail
  is `firstname.lastname@example.com` (no number). Students and teachers never share a name.
  Seed admins are `admin.1@example.com` … `admin.3@example.com`. `example.com` is reserved for
  examples (RFC 2606), so it is never a real mailbox.
- **First admin:** its e-mail becomes `admin@example.com` (Makefile default
  `AUTH_ADMIN_EMAIL`). `make seed SEED_PASSWORD=<10+ characters>` also gives the first admin that
  password: the seed changes it through `PATCH /users/{id}` and then updates the Secret
  `auth-admin`, so the next run still logs in. Without `SEED_PASSWORD` the first admin is not
  touched. The password still lives only in Secrets, never in the repo (rule 8, decision 028).
- **Same amounts as decision 027:** 300 students, 30 teachers, 3 seed admins, 20 rooms, 60
  classes, logins for all. Password hashing stays strong argon2 (about 40 s for all logins).
- **Old data:** a cluster from before this change is recreated once:
  `make down && make up && make seed SEED_PASSWORD=adminadmin`.

## Why

- **One place to read and change.** Anyone who wants to know what test data exists opens one
  file; the curriculum data of the next steps goes there too.
- **Services without demo code.** A seed inside a service is code that runs on every upgrade in
  every environment; it also made class-service log in as admin just to find demo teachers.
- **Unique names.** Logging in as "Ana Popescu" should mean one person; numbered duplicates are
  confusing in the UIs and in a presentation.
- **`example.com`.** Reserved like `.example`, but it reads like a normal address.
- **First admin in the same password rule.** One password to remember for every login on the
  local cluster, still set only from the command line.

## Trade-offs

- A fresh cluster has no data until `make seed` runs; `make up` alone shows empty lists.
- The UIs' and services' unit tests that used `@example.org` / `@uni.example` addresses are
  changed to `@example.com` with the rest of the code (no behaviour change).
- The seed script can change the first admin's password and the Secret `auth-admin`; a typo in
  `SEED_PASSWORD` changes it for everyone. Running `make seed SEED_PASSWORD=...` again fixes it.
- Unique full names cap the default lists at about 500 people (25 first × 20 last names); more
  people need longer name lists.
