# admin-ui

Roadmap steps 20, 51, 54, 55. Decisions: [043 — Admin UI](../../docs/decisions/043-admin-ui.md),
[051 — students and teachers](../../docs/decisions/051-admin-manages-people.md),
[052 — holidays](../../docs/decisions/052-holidays.md),
[046 — change and delete logins](../../docs/decisions/046-admin-edits-users.md),
[026 — Student UI, the copy rule](../../docs/decisions/026-student-ui.md),
[022 — Teacher UI](../../docs/decisions/022-teacher-ui.md),
[025 — gateway](../../docs/decisions/025-gateway.md). Spec: P4 in [spec.md](../../docs/spec.md).

The **web UI for admins** of RMO University: log in, manage logins on the **Users** page, students and
teachers on the **People** page, enrol students in courses on the **Enrolments** page (UC13), set holidays on the **Holidays**
page, log out. It is a copy of [teacher-ui](../teacher-ui/README.md); login, session, nginx and security
headers work the same and are described there.

> Status: done (steps 20, 51, 54, 55). Vitest (91) and the chart and gateway tests pass; the image
> builds.

## Users page

| Part   | What it does                                                                                                                                                                       | Call (through the gateway)                   |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| Table  | e-mail, role, linked person or not; role filter; Previous / Next, 50 per page                                                                                                      | `GET /api/auth/users?role=&limit=50&offset=` |
| Create | e-mail, password (≥ 10 characters), role, optional person id → a new login                                                                                                         | `POST /api/auth/users`                       |
| Edit   | e-mail, role, new password (empty: unchanged), person id; only what changed is sent; starts from the login as it is now, not from an earlier cancelled edit; not on your own login | `PATCH /api/auth/users/{id}`                 |
| Delete | asks "Delete …? Yes / No" in the row first; not on your own login; after the last row of a page, the page before                                                                   | `DELETE /api/auth/users/{id}`                |

Errors are shown as text: e-mail already used (`409 email_taken`), the last admin
(`409 last_admin`: it can never be deleted or lose the admin role), a wrong field (`422`), the
service not reachable (`503`, with **Try again**).

## People page (decision 051)

| Part   | What it does                                                               | Call (through the gateway)                               |
| ------ | -------------------------------------------------------------------------- | -------------------------------------------------------- |
| Switch | Students or Teachers                                                       | —                                                        |
| List   | everyone by name, with e-mail, group or department, and the id for a login | `GET /api/people/students` or `…/teachers`, pages of 200 |
| Find   | filters by name or e-mail in the browser                                   | —                                                        |
| Edit   | name, e-mail, group or department, in the row                              | `PATCH /api/people/{students,teachers}/{id}`             |
| Delete | asks "Delete …?" first; courses and enrolments keep the id                 | `DELETE /api/people/{students,teachers}/{id}`            |
| New    | adds a student or teacher and shows the new id; the login is made on Users | `POST /api/people/students` or `…/teachers`              |

people-service accepts these writes from admins only (decision 050).

## Enrolments page (UC13)

| Part    | What it does                                                                                    | Call (through the gateway)                                                                     |
| ------- | ----------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Student | every student by name, a filter on name or e-mail                                               | `GET /api/people/students?limit=200&offset=`                                                   |
| Study   | programme, semester number, current semester and the student's courses; "No programme" on a 404 | `GET /api/curriculum/students/{id}/overview`                                                   |
| Courses | the current semester's courses of that programme and semester number, not taken yet             | `GET /api/curriculum/subjects?programme_id=&semester_number=`, `…/courses?semester_id=&limit=` |
| Enrol   | enrols the student in the chosen course                                                         | `POST /api/curriculum/course-enrolments`                                                       |

curriculum-service checks the rule itself (decision 031); its `409` and `422` texts are shown as
they come.

## Holidays page (decision 052)

| Part   | What it does                                                         | Call (through the gateway)             |
| ------ | -------------------------------------------------------------------- | -------------------------------------- |
| List   | every holiday by first day: name, first and last day, number of days | `GET /api/schedule/holidays?limit=200` |
| New    | name, first day (date picker) and number of days (1–60)              | `POST /api/schedule/holidays`          |
| Delete | asks "Delete …?" first                                               | `DELETE /api/schedule/holidays/{id}`   |

On a holiday the student timetable shows its name and no classes, and attendance-service refuses
to open a check-in (`409 holiday`).

## What differs from teacher-ui

| File            | admin-ui                                                                                     |
| --------------- | -------------------------------------------------------------------------------------------- |
| `src/portal.ts` | role `admin`, title `Admin portal`, storage key `admin-ui.refresh_token`, `keepLogin: "tab"` |
| `src/nav.ts`    | four tabs: Users, People, Enrolments, Holidays                                               |
| `src/pages/`    | per page a data file and a view: `users`, `people`, `enrolments`, `holidays`; `demo.ts` tour |
| `tests/pages/`  | the tests of those pages and of the tour steps                                               |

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
- **Change and delete with guards:** the last admin can never be deleted or lose the role, and
  nobody edits or deletes their own login here (decision 046).

## Tests

| Test       | Checks                                                                                    |
| ---------- | ----------------------------------------------------------------------------------------- |
| users list | rows with e-mail, role, linked person; role filter and paging send the right query        |
| create     | the form sends the body; the new login shows in the list; `409` and `422` show the text   |
| edit       | only changed fields sent; a cancelled edit is forgotten; `409 last_admin` shown           |
| delete     | asks first; not on your own login; the page before after the last row                     |
| enrolments | courses of the student's programme and semester only; enrol; `409` and `422` texts shown  |
| people     | students and teachers listed by name, search, add, edit, delete (ask first), `409`, `503` |
| holidays   | list with first and last day, add (first day + days), `422` explained, delete, `503`      |
| errors     | `503` alert with Try again; a non-admin login is refused (shared test)                    |
| gateway    | `/api/auth/users` and `/api/auth/users/{id}` only on `admin.localhost`                    |
| copy rule  | `test_web_uis.py` covers three UIs                                                        |

## Demo mode

[Decision 053](../../docs/decisions/053-guided-demo-tours.md). **Enter demo** in the top bar starts a short guided tour for the presentation: the logins, creating a login, students and teachers, enrolling a student, and holidays. Each
**Next** opens a page and highlights one part with a small box; **Exit demo** or Esc ends it. The
tour is shared by the three UIs (`src/components/DemoTour.tsx`); the steps of this UI are in
`src/pages/demo.ts`. See also [demo mode](../demo/README.md).
