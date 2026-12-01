# 043. Admin UI: the third copy, with a Users page on its own host

- Status: Accepted; list and create only: superseded by [046](046-admin-edits-users.md); People tab added by [051](051-admin-manages-people.md)
- Date: 2026-11-21

## Context

Roadmap step 20, spec P4. The portal has a Teacher UI (decision 022) and a Student UI
(decision 026), but no UI for the `admin` role. Today an admin creates logins in the
auth-service Swagger page through a port-forward, which only a developer can do.

auth-service already has the admin API `/users` (decision 019): list, create, read, change and
delete users. It checks the caller's role in its own database, not only in the token. The gateway
(decision 025) keeps `/users` inside the cluster: every route in its allow-list is published on
every UI host, so a public `/users` would also be reachable from the teacher and student hosts.

Decision 026 planned the Admin UI as "copy, change `portal.ts`" and said to revisit the copies
after the third one.

## Decision

**`services/admin-ui/` is a copy of `services/teacher-ui/`, with the role `admin` in
`src/portal.ts` and one page of its own: Users. The gateway publishes the users list and create
call on the admin host only.**

- **Copy, as decision 026.** Same stack and rules as decision 022: Vite, React, TypeScript,
  nginx, access token in memory, refresh token in `sessionStorage` (`keepLogin: "tab"`), security
  headers, `/health` only. Per-UI files, as in decision 035: `src/portal.ts`, `src/nav.ts`,
  `src/pages/` and `tests/pages/`. The equality test (`deploy/tests/test_web_uis.py`) gets a third
  entry.
- **One page, Users.**
  - A table of logins: e-mail, role, linked person or not. A role filter and Previous / Next
    pages of 50 (`GET /api/auth/users?role=&limit=&offset=`).
  - A form to create a login: e-mail, password (at least 10 characters), role, and an optional
    person id for a student or teacher (`POST /api/auth/users`). Errors are shown as text:
    `409 email_taken`, `422` with the field that is wrong.
  - No change and no delete in the UI. Those stay in the Swagger page for now.
- **Admin routes on the admin host only.** The gateway chart gets a list `adminApis` with its own
  Ingress `gateway-admin`, rendered for `adminHost` (`admin.localhost`) only. It holds one route:
  `/api/auth/users`, **exact**, so only the list and the create call are reachable.
  `/api/auth/users/{id}` (change, delete) stays inside the cluster. `admin.localhost` also joins
  `hosts`, so the login, refresh, logout and me routes work there as on the other hosts.
- **Access and deploy.** `https://admin.localhost:8443`. Chart `deploy/helm/admin-ui/` (copy of
  the teacher-ui chart): HTTPS-only Ingress, carbon-aware, 2 replicas, no `affinity`. `admin-ui`
  joins `SERVICES` in the Makefile. CI needs no change (decision 023 finds every `package.json`).
- **Tests.** Vitest for the Users page: list, filter, paging, create, `409`, `422`, `503`.
  Gateway chart tests: `/api/auth/users` exists on `admin.localhost` and on no other host, and
  `/api/auth/users/{id}` is not routed. The UI copy test covers three UIs.

## Why

- **A Users page, not only login and logout.** The roadmap step said "minimal: login, logout",
  but an admin UI without any admin task shows nothing new. Creating logins is the one admin task
  that today needs a developer, and the API for it already exists.
- **A separate Ingress on the admin host.** Publishing `/users` in the shared allow-list would put
  it on the teacher and student hosts too. auth-service would still refuse them (it checks the
  role in its database), but a route that no page on that host uses should not exist there.
  Defence in depth, at the cost of one more small Ingress.
- **Exact path, list and create only.** Changing a role or deleting a user has bigger effects
  (decision 019: the last admin, ended sessions). Keeping `/users/{id}` inside the cluster keeps
  the public surface to what the page uses.
- **Still a copy, no shared package.** Decision 026 said to revisit after the third copy. A shared
  package changes every UI Dockerfile and the CI job of decision 023, a tooling step of its own.
  With two steps left in the project, the copy and its equality test are cheaper. A later decision
  can still extract the shared files; the test shows which ones.

## Trade-offs

- A third copy of about 400 lines of source and 400 of tests. A shared fix is made three times;
  the equality test catches a forgotten copy.
- The person id is typed by hand. A picker that searches people-service is left out to keep the
  step small.
- An admin token in the browser can create admin logins. That is what the role is for; the
  gateway's login rate limit and the role check in auth-service stay as they are.
