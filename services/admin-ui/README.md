# admin-ui

Roadmap step 20. Decisions: [043 — Admin UI](../../docs/decisions/043-admin-ui.md),
[046 — change and delete logins](../../docs/decisions/046-admin-edits-users.md),
[026 — Student UI, the copy rule](../../docs/decisions/026-student-ui.md),
[022 — Teacher UI](../../docs/decisions/022-teacher-ui.md),
[025 — gateway](../../docs/decisions/025-gateway.md). Spec: P4 in [spec.md](../../docs/spec.md).

The **web UI for admins** of RMO University: log in, manage logins on the **Users** page, log
out. It is a copy of [teacher-ui](../teacher-ui/README.md); login, session, nginx and security
headers work the same and are described there.

> Status: built. Vitest (55, of which 8 for the Users page) and the chart and gateway tests pass;
> the image builds (Linux). Live test in the cluster not done yet; macOS and Windows untested.

## Users page

| Part   | What it does                                                                        | Call (through the gateway)                   |
| ------ | ----------------------------------------------------------------------------------- | -------------------------------------------- |
| Table  | e-mail, role, linked person or not; role filter; Previous / Next, 50 per page       | `GET /api/auth/users?role=&limit=50&offset=` |
| Create | e-mail, password (≥ 10 characters), role, optional person id → a new login          | `POST /api/auth/users`                       |
| Edit   | e-mail, role, new password (empty: unchanged), person id; only what changed is sent | `PATCH /api/auth/users/{id}`                 |
| Delete | asks "Delete …? Yes / No" in the row first                                          | `DELETE /api/auth/users/{id}`                |

Errors are shown as text: e-mail already used (`409 email_taken`), the last admin
(`409 last_admin`: it can never be deleted or lose the admin role), a wrong field (`422`), the
service not reachable (`503`, with **Try again**).

## What differs from teacher-ui

| File            | admin-ui                                                                                     |
| --------------- | -------------------------------------------------------------------------------------------- |
| `src/portal.ts` | role `admin`, title `Admin portal`, storage key `admin-ui.refresh_token`, `keepLogin: "tab"` |
| `src/nav.ts`    | one tab: Users                                                                               |
| `src/pages/`    | `users.ts` (calls), `Users.tsx` (table and form)                                             |
| `tests/pages/`  | the Users page tests                                                                         |

Everything else must stay identical to teacher-ui and student-ui; `deploy/tests/test_web_uis.py`
checks it.

## Access

`https://admin.localhost:8443`. The gateway serves the auth routes on this host like on the
others, and **only here** also `/api/auth/users` and `/api/auth/users/{id}` (decisions 043, 046).

## Run it

```sh
make up                             # everything, admin-ui included
make deploy SERVICE=admin-ui        # after a code change
# then open https://admin.localhost:8443 and log in as admin@example.com (make passwords)
npm ci && npm test                  # Vitest, fetch mocked
```

## Why

- **A Users page:** creating logins is the one admin task that needed a developer and Swagger.
- **`/users` on the admin host only:** a route no page on the teacher or student host uses should
  not exist there, even though auth-service would refuse those callers anyway.
- **List and create only:** changing a role or deleting a login has bigger effects (decision 019);
  it stays inside the cluster.

## Tests

| Test       | Checks                                                                                  |
| ---------- | --------------------------------------------------------------------------------------- |
| users list | rows with e-mail, role, linked person; role filter and paging send the right query      |
| create     | the form sends the body; the new login shows in the list; `409` and `422` show the text |
| errors     | `503` alert with Try again; a non-admin login is refused (shared test)                  |
| gateway    | `/api/auth/users` only on `admin.localhost`; `/api/auth/users/{id}` not routed          |
| copy rule  | `test_web_uis.py` covers three UIs                                                      |

## Demo mode

**Enter demo** in the top bar starts a short guided tour for the presentation: the logins and creating a login. Each
**Next** opens a page and highlights one part with a small box; **Exit demo** or Esc ends it. The
tour is shared by the three UIs (`src/components/DemoTour.tsx`); the steps of this UI are in
`src/pages/demo.ts`. See also [demo mode](../demo/README.md).
