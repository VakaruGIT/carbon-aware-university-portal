# 028. Seed password chosen at seed time; existing seed logins are reset to it

- Status: Accepted; the e-mail domain is changed by [030](030-one-seed.md)
- Date: 2026-11-03
- Replaces the password part of [decision 027](027-make-seed.md); the rest of 027 stays.

## Context

Decision 027 gives all seed logins one **random** password (Secret `seed-users`), shown by
`make passwords`. In use, the team wants one password they can type and remember on their own PC
(asked for: `admin`). Two rules limit that:

- auth-service refuses passwords under 10 characters (decision 019), for every user;
- CLAUDE.md rule 8: no passwords in the repo.

A second problem: the seed only creates missing logins, so changing the Secret later would not
change the password of the 333 logins that already exist.

## Decision

- **`make seed SEED_PASSWORD=<at least 10 characters>`** sets the password of all seed logins,
  e.g. `make seed SEED_PASSWORD=adminadmin`. The Makefile checks the length, then creates or
  replaces the Secret `seed-users` with it. Nothing is written into the repo.
- **Without `SEED_PASSWORD`** nothing changes from decision 027: a random password is made once
  and kept.
- **When `SEED_PASSWORD` is given, existing seed logins are reset to it:** the script sends
  `PATCH /users/{id}` with the new password for every login of the `@seed.example` domain
  (never the first admin or any other user). It runs one after the other, like the creates. The
  summary counts them as `updated`. auth-service ends the old sessions of a changed user (its rule
  for a new password).
- The 10-character minimum of auth-service stays.

## Why

- **Chosen at seed time, not fixed in `values.yaml`.** The password still lives only in a
  Secret of the local cluster (rule 8), and each person picks what they like.
- **Reset only on request.** Resetting costs one argon2 hash per login (about 40 s for 333); a
  plain `make seed` should stay fast and must not undo a password someone changed by hand.
- **Not `admin` itself.** Lowering the minimum would weaken login for real users too, only to save
  five characters on a test cluster.

## Trade-offs

- A short, guessable password like `adminadmin` for 334 accounts, three of them admins. Fine on a
  cluster bound to `127.0.0.1`; never on a shared one (as in decision 027).
- `SEED_PASSWORD` is typed on the command line and may end up in the shell history.
