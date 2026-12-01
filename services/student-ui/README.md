# student-ui

Roadmap steps 19, 29, 30, 34 and 55. Decisions: [026 — Student UI](../../docs/decisions/026-student-ui.md),
[022 — Teacher UI](../../docs/decisions/022-teacher-ui.md) (same stack and rules),
[025 — gateway](../../docs/decisions/025-gateway.md),
[019 — auth-service](../../docs/decisions/019-auth-service-jwt.md).
Spec: P4 in [spec.md](../../docs/spec.md).

The **web UI for students** of RMO University: log in, then **Timetable**, **My courses**, **My
programme**, **Profile** ([decision 035](../../docs/decisions/035-student-pages.md)) and
**Check-in** ([decision 040](../../docs/decisions/040-student-check-in-page.md)), log out. Look: [design system](../../docs/design-system.md).

| Page         | Path                                                           | Data (through the gateway)                                                                                                                                       |
| ------------ | -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Timetable    | `/timetable` (`?week=2026-11-09`, `?view=month&month=2026-11`) | overview (curriculum), classes of its courses (schedule), rooms, teacher names, holidays (052); dates from the semester; a holiday shows its name and no classes |
| My courses   | `/courses`                                                     | the same, as a table with ECTS and sessions                                                                                                                      |
| My programme | `/programme`                                                   | overview, `GET /api/curriculum/subjects?programme_id=`                                                                                                           |
| Profile      | `/profile`                                                     | `GET /api/people/students/{id}`, overview                                                                                                                        |

About 5 calls in total; no service asks another one when reading.

It is a **copy of [teacher-ui](../teacher-ui/README.md)**. The only source file that differs is
`src/portal.ts`:

| Setting     | Value                          |
| ----------- | ------------------------------ |
| role        | `student`                      |
| title       | `Student portal`               |
| denied text | `This portal is for students.` |
| storage key | `student-ui.refresh_token`     |

Screens, login flow, token handling, nginx, security headers and the Vitest tests are the same as
in the teacher-ui README; read them there. A static React app served by nginx: stateless,
**carbon-aware**, moved between regions by the region-scheduler, 2 replicas.

> Status: done. Live-tested in Chrome through the gateway: a seed student sees 12 sessions in the
> timetable, 6 courses with 30 ECTS, the BCS curriculum with semester 1 marked, the profile and a
> holiday; the data calls all `200`; phone layout as a list; HTTPS, hidden routes `404`, a region
> move with no failed request.

## Check-in (step 34)

[Decision 040](../../docs/decisions/040-student-check-in-page.md). Tab `/check-in`: with
`?code=` it sends `POST /api/attendance/check-ins` at once, or after the login when the student
was logged out; without a code it shows the student's last check-ins. student-ui keeps the login
across tabs (`portal.ts` `keepLogin: "device"`, refresh token in `localStorage`), so a link
opened by the phone camera is already logged in. How to test it:
[docs/testing-check-in.md](../../docs/testing-check-in.md).

Code: `src/pages/CheckIn.tsx` (sends each code once, also under StrictMode; removes it from the URL so a
reload does not resend it). Tests: `tests/pages/checkin.test.tsx` (checked in at once, login then
check-in with the token in `localStorage`, every refusal message, StrictMode, no code).

## Change it

- **Something every UI shares** (refresh, retry, a page, nginx, a dependency): change it in
  `teacher-ui` **and** here, the same way. `deploy/tests/test_web_uis.py` fails CI when a file
  differs (except the per-UI paths below; in `package.json` and `package-lock.json` only the name and
  description may differ). For a dependency: `npm install <pkg>@<version>` in both folders.
- **Something only for students** (decision 035): `src/portal.ts`, `src/nav.ts` (tabs and
  routes), `src/pages/` and `tests/pages/`. Only these paths may differ from teacher-ui.

## Access and configuration

`https://student.localhost:8443` through the [gateway](../../deploy/helm/gateway/README.md):
the `/api/auth` routes and the `http://` → `https://` redirect come from there, so
`student.localhost` is listed in the gateway's `hosts`. The browser warns once about the
self-signed certificate.

| Setting        | Default             | Meaning                                         |
| -------------- | ------------------- | ----------------------------------------------- |
| `ingress.host` | `student.localhost` | HTTPS-only Ingress; also in the gateway `hosts` |
| `replicas`     | `2`                 | one pod can move while the other serves         |
| `resources`    | 20m CPU / 32Mi      | small; limit 128Mi                              |

No secrets in the image or the chart. Pods run as the nginx user (uid 101), read-only filesystem,
only `/tmp` writable.

## Run it

```sh
make up                               # everything, student-ui included
make deploy SERVICE=student-ui        # after a code change: rebuild and roll out
# then open https://student.localhost:8443
```

**A student login:** an admin creates it with `POST /users` in the auth-service Swagger (see
teacher-ui README, "Run it"), with `"role": "student"` and the id of a student in people-service.

Local development without Kubernetes: `npm ci && npm run dev` in this folder (Vite proxies the
four auth routes to a port-forwarded auth-service, `vite.config.ts`).

## Why

- **Why a copy and not a shared package?** Decision 026: a shared npm package changes the
  Dockerfiles and CI (each UI folder is built on its own, decision 023). The copy works today; the
  equality test keeps the copies the same. The Admin UI is the third copy.
- **Why one `portal.ts`?** The difference between the UIs is one short file, easy to review.

## Tests

`npm test`: the shared tests of teacher-ui (login, session, contrast; see its README) plus
`tests/pages/` for the student pages (fake gateway in `tests/pages/gateway.ts`):

| Test                | Checks                                                                                                                                                                     |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| timetable           | this week with dates (Mon 2 Nov …), today marked, each session in its day and slot; default page `/timetable`                                                              |
| weeks               | Next / Previous / This week, the week in the URL; stops at the first and last week; days before the start have no classes; outside the semester it opens on the first week |
| month               | a month calendar with the sessions per day, the month in the URL; a day opens its week; stops at the semester's months                                                     |
| own data, few calls | only the logged-in student's overview; classes and teachers asked with all ids in one call; 5 data calls (with holidays)                                                   |
| my courses          | ECTS, teacher, sessions per course; total ECTS                                                                                                                             |
| my programme        | every semester number, the current one marked                                                                                                                              |
| profile             | name, group, programme                                                                                                                                                     |
| no programme        | a notice, no grid                                                                                                                                                          |
| service down        | an alert with "Try again"; the top bar keeps working; retry loads the page                                                                                                 |
| gateway 404         | a route the gateway does not serve is an error, not "not enrolled"                                                                                                         |

## Done when (tested locally before merge)

1. `make deploy SERVICE=student-ui`: 2 pods `Ready`; `https://student.localhost:8443` shows the
   login page; `http://student.localhost:8080` redirects there.
2. A student account logs in and sees its timetable; a teacher account is refused; a reload
   keeps the login; "Log out" returns to the login page.
3. Region move: a request loop against the UI shows 0 failed requests.

## Trade-offs

- Two (later three) copies of the same code; a fix is made in each.
- The refresh token is readable by any script in the page (`localStorage`), as in the
  teacher-ui.

## Demo mode

[Decision 053](../../docs/decisions/053-guided-demo-tours.md). **Enter demo** in the top bar starts a short guided tour for the presentation: the timetable, a holiday in it, the courses, and the QR check-in. Each
**Next** opens a page and highlights one part with a small box; **Exit demo** or Esc ends it. The
tour is shared by the three UIs (`src/components/DemoTour.tsx`); the steps of this UI are in
`src/pages/demo.ts`. See also [demo mode](../demo/README.md).
