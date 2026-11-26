# 046. The admin UI also changes and deletes logins

- Status: Accepted
- Date: 2026-11-25
- Supersedes the "list and create only" part of [043](043-admin-ui.md)

## Context

Decision 043 gave the Admin UI a Users page that lists and creates logins, and kept
`/api/auth/users/{id}` (change, delete) inside the cluster. In use, an admin also needs to fix a
wrong e-mail, reset a password, change a role or remove a login, and today only Swagger can.

## Decision

- The gateway publishes `/api/auth/users` as a **prefix** on the admin host, so
  `/api/auth/users/{id}` (PATCH, DELETE) is reachable there too. Still on no other host.
- The Users page gets **Edit** (e-mail, role, new password, person id) and **Delete** on each row.
  Delete asks "Delete …? Yes / No" inside the row first.
- auth-service keeps its rules (decision 019): the last admin cannot be deleted or demoted
  (`409 last_admin`, shown as text), and a new password or role ends that user's sessions.

## Why

- These are normal admin tasks; Swagger needs a port-forward and a developer.
- The risky cases are already guarded in auth-service, which checks the caller's role in its own
  database, not only in the token.
- The route stays on the admin host only (043), so the teacher and student hosts do not get it.

## Trade-offs

- A stolen admin token can now also delete logins from outside the cluster, not only create them.
  The admin host is local only (k3d binds 127.0.0.1), and tokens live 15 minutes.
