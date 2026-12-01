# teacher-ui

Roadmap step 18. Decisions: [022 — Teacher UI](../../docs/decisions/022-teacher-ui.md),
[019 — auth-service](../../docs/decisions/019-auth-service-jwt.md),
[012 — HTTP/REST between services](../../docs/decisions/012-http-rest-between-services.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md),
[025 — gateway](../../docs/decisions/025-gateway.md),
[039 — attendance page](../../docs/decisions/039-teacher-attendance-page.md) (step 33),
[042 — anomaly-service](../../docs/decisions/042-anomaly-service.md) (Warnings tab, step 41).
Spec: P4 in [spec.md](../../docs/spec.md). Talks to [auth-service](../auth-service/README.md).

The **web UI for teachers**: log in, take attendance with a QR code (UC7), add weekly classes to
own courses (UC12), read the AI warnings (UC10). It is the first of three role UIs; the Student UI
and Admin UI (steps 19–20) copy its structure.

A static React app served by nginx, so it is stateless: **carbon-aware**, moved between
regions by the region-scheduler, 2 replicas.

> Status: done (steps 18, 33, 36, 41, 50, 53, 55). Automated tests pass; live-tested in k3d and
> Chrome: teacher login, student refused, reload keeps the login, logout, hidden API paths `404`,
> security headers, check-in with a phone, and a region move with no failed
> request.

## Screens and flow

Look and components: [design system](../../docs/design-system.md) (decision 034).

| Screen           | When                                       | What it shows                                                                                                                                                                     |
| ---------------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Login            | no session                                 | centered card: logo, "RMO University", portal name, e-mail, password, "Log in"; a red alert on failure                                                                            |
| Me               | logged in as a `teacher`                   | top bar (logo, e-mail, tabs, "Enter demo", "Log out"), a card: "Logged in as teacher"                                                                                             |
| Denied           | login worked but the role is not `teacher` | "This portal is for teachers." and the login form                                                                                                                                 |
| Attendance (039) | tab `/attendance`                          | the teacher's classes with **Start check-in** / **Show QR**; the check-in screen (`?session=<id>`): large QR, "changes in N s", "present: 27 of 30", **End check-in**             |
| Classes (UC12)   | tab `/classes`                             | the teacher's weekly classes (day, time, course, room) and an **Add a class** form: own course, room, day, start, end; schedule-service's reason when the room or teacher is busy |

1. **Log in:** `POST /api/auth/login` with e-mail and password. `401` → "Wrong e-mail or
   password." (the same text for both, as auth-service). No answer → "The server is not
   reachable. Try again later."; other errors → "Something went wrong. Try again later."
2. **Role check:** the token pair carries `role`. If it is not `teacher`, the UI calls
   `POST /api/auth/logout`, forgets the tokens and shows the Denied screen.
3. **Me page:** `GET /api/auth/me` with the access token gives `email` and `role`.
4. **Reload:** the access token is gone (memory only). If a refresh token is in
   `sessionStorage`, the UI calls `POST /api/auth/refresh`, stores the **new** pair (refresh
   tokens work once) and runs the same role check as after a login: a teacher sees the Me
   page, any other role is logged out and sees Denied. If the refresh fails, it shows Login.
5. **A `401` on a call** is retried once after a refresh; if that fails too, back to Login.
   Only one refresh runs at a time (parallel calls wait for the same answer, because a refresh
   token works once), and `/login` and `/refresh` are never retried.
6. **Log out:** `POST /api/auth/logout` with the refresh token, then clear `sessionStorage` and
   memory. The UI clears its own state even if the call fails.

**Attendance (step 33, [decision 039](../../docs/decisions/039-teacher-attendance-page.md)).**
The list reads `GET /api/schedule/classes?teacher_id=<me>`, `GET /api/curriculum/courses?teacher_id=<me>`,
`GET /api/curriculum/subjects/{id}` per subject, `GET /api/schedule/rooms` and
`GET /api/attendance/sessions?open=true`. **Start check-in** sends `POST /api/attendance/sessions`;
the screen fetches `…/sessions/{id}/code` again when `expires_in` runs out and `…/sessions/{id}`
every 5 s; **End check-in** sends `POST …/close`. `409 session_already_open` opens the existing
session; `409 session_closed` (15 min passed) shows the final count; `409 holiday` shows schedule-service's
text ("… is a holiday (Winter break): no check-in today.", decision 052); `403` "You do not
teach this class."; any other failure "The check-in could not start. Try again in a moment." The QR is drawn by `qrcode.react` as an `<svg>` (no `data:` URL, the CSP stays
`'self'`). Writes go through `session.postJson` (shared with student-ui, same `401` refresh).

**Classes (UC12).** The list is the one of the Attendance tab. The form offers the teacher's
courses (`GET /api/curriculum/courses?teacher_id=<me>` with subject names) and every room
(`GET /api/schedule/rooms`), and sends `POST /api/schedule/classes` with course, room, weekday
and times. schedule-service takes the teacher and semester from the course (decision 032); its
`409` text (room or teacher busy) and `422` text are shown as they come.

**Names ([decision 041](../../docs/decisions/041-check-in-names-and-teacher-scope.md)):**
under the counts, **Present** (name, time) and **Missing** lists, from `…/sessions/{id}/roster` (once),
`…/sessions/{id}/check-ins` (every 5 s) and `GET /api/people/students?id=…` (50 ids per call); if
people-service is down they say "Names not available" and are tried again every 5 s.

Tokens: access token in memory only; refresh token in `sessionStorage` (never `localStorage`,
never a cookie). The role is a TypeScript union `Role = "student" | "teacher" | "admin"`.
Details and reasons: decision 022.

**QR link (step 34, [decision 040](../../docs/decisions/040-student-check-in-page.md)).**
The QR holds `https://student.<same host and port>/check-in?code=…` (the page's host with
`teacher.` replaced by `student.`), so a phone camera opens the student portal; the same link is
shown under the QR. How to test it: [docs/testing-check-in.md](../../docs/testing-check-in.md).

**Warnings (step 41, [decision 042](../../docs/decisions/042-anomaly-service.md)).** The
students whose attendance looks unusual in the teacher's courses, from the AI scan, which runs when power is green:
student, course, attendance (with the class average) and the reason, marked "AI text" (written by
the LLM) or "Standard text" (the template). It reads `GET /api/anomaly/warnings?limit=200`
(anomaly-service narrows it to the teacher's own courses by the token),
`GET /api/curriculum/courses?teacher_id=<me>` and `…/subjects/{id}` for course names, and
`GET /api/people/students?id=…` for names; if people-service is down the list still shows, with
"Name not available". The page says the warning is a hint, not a verdict.

## How it reaches the APIs

The browser only talks to the UI's own origin, `https://teacher.localhost:8443`. The
[gateway](../../deploy/helm/gateway/README.md) (decision 025) sends the public `/api/...` routes
of that host to the services, with HTTPS at the edge; everything else reaches this nginx:

| Path                            | Served by                                                             |
| ------------------------------- | --------------------------------------------------------------------- |
| public `/api/...` routes        | the gateway → auth-service, people-service, schedule-service          |
| `/`                             | nginx: the built React app; unknown paths return `index.html` (SPA)   |
| any other `/api` or `/api/*`    | nginx: `404` (an API path that is not public never gets the app page) |
| `/assets/*`                     | nginx: the built files; a missing one is `404`, not the app page      |
| `/health`                       | nginx answers `200 ok` (Kubernetes liveness and readiness)            |
| `http://teacher.localhost:8080` | the gateway: permanent redirect to `https://teacher.localhost:8443`   |

On every answer nginx sends `Content-Security-Policy: default-src 'self'; frame-ancestors 'none';
base-uri 'self'; form-action 'self'`, `X-Frame-Options: DENY` and `X-Content-Type-Options:
nosniff` (file `security-headers.conf`, included in each location). API answers get
`Cache-Control: no-store` from the gateway.

No `/metrics`: UIs are exempt from rule 3's metrics endpoint (decision 022).

## Configuration

The image has no runtime settings and knows no service address. The chart has these values:

| Setting              | Default             | Meaning                                                                                              |
| -------------------- | ------------------- | ---------------------------------------------------------------------------------------------------- |
| `ingress.host`       | `teacher.localhost` | `https://teacher.localhost:8443` (Traefik ingress, HTTPS only); also listed in the gateway's `hosts` |
| `ingress.extraHosts` | `[]`                | more host names, only while `make phone` runs (decision 040)                                         |
| `replicas`           | `2`                 | one pod can move while the other serves                                                              |
| `resources`          | 20m CPU / 32Mi      | small; limit 128Mi                                                                                   |

No secrets in the image or the chart: the UI holds no password or key. The pods run as the
nginx user (uid 101) with a read-only filesystem; only `/tmp` is writable (pid and temp files).

## Run it

```sh
make up                               # cluster, Postgres, gateway, services (teacher-ui included)
make deploy SERVICE=teacher-ui        # after a code change: rebuild and roll out
# then open https://teacher.localhost:8443 (accept the self-signed certificate once)
```

Teacher logins come from `make seed` (`make passwords` prints the password); `make demo` opens
this UI with a teacher's e-mail filled in. An admin adds more on the Users page of the Admin UI.

Local development without Kubernetes: `npm ci && npm run dev` in this folder; Vite proxies
the four public auth routes (`/api/auth/login`, `/refresh`, `/logout`, `/me`) to a
port-forwarded auth-service (`vite.config.ts`).

## Code layout

```text
services/teacher-ui/
  Dockerfile  .dockerignore  nginx.conf  security-headers.conf  package.json  package-lock.json
  tsconfig.json  vite.config.ts  index.html
  src/
    main.tsx  App.tsx            # picks the screen from the session state
    index.css                    # design tokens, Tailwind, font (decision 034)
    lib/utils.ts                 # cn(): joins Tailwind classes
    components/ui/               # shadcn/ui: button, input, label, card, alert
    components/Brand.tsx         # logo, "RMO University", portal name
    components/AppShell.tsx      # top bar and content column after login
    components/Login.tsx         # the login card (e-mail prefilled from ?email=)
    components/DemoTour.tsx      # "Enter demo": the guided tour
    lib/demo.ts  pages/demo.ts   # tour engine; this UI's tour steps
    lib/pages.ts  nav.ts         # page props; tabs and routes
    portal.ts                    # role, title, texts: the only file that differs from student-ui
    messages.ts                  # the texts shown for failed logins
    auth/types.ts                # Role, TokenPair, Me
    auth/api.ts                  # fetch calls to /api/auth, problem+json errors
    auth/session.ts              # tokens: access in memory, refresh in sessionStorage
    pages/Me.tsx  pages/attendance.ts (data, TIMING)
    pages/classes.ts  pages/Classes.tsx    # UC12: my classes, add a class
    pages/Attendance.tsx         # 039: my classes, check-in screen with the QR
    pages/warnings.ts  pages/Warnings.tsx  # 042: the AI scan's warnings of my courses
  public/logo.svg  favicon.svg   # copies of docs/design/
  tests/                         # Vitest, fetch mocked; contrast.test.ts checks the tokens
```

## Why

- **Why no proxy in nginx any more?** Decision 022 had one for `/api/auth` until the gateway
  existed. Decision 025's gateway routes all public APIs on the UI's own host, so nginx serves
  static files only and needs no CORS.
- **Why is the role in `src/portal.ts`?** Decision 026: the Student and Admin UIs are copies of
  this folder; only `portal.ts` differs, and `deploy/tests/test_web_uis.py` checks the rest stays
  identical.
- **Why is the refresh token in `sessionStorage`?** A reload keeps the teacher logged in and
  closing the tab ends the session. Memory only would log out on every reload.
- **Why does the UI refuse students and admins?** One UI per role. It is a convenience; the
  APIs still check the role in the token.
- **Why no `/metrics`?** nginx has no Prometheus endpoint without an extra container.

## Tests

`npm test` in this folder (Vitest + Testing Library). Vital paths only; `fetch` is mocked, no
network and no cluster.

| Test                                                   | Checks                                                                                                                                                                                                         |
| ------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| login keeps the refresh token in the UI's storage only | the refresh token is in `sessionStorage`, not in `localStorage`; the access token only in memory                                                                                                               |
| wrong password                                         | shows the error text, stores nothing                                                                                                                                                                           |
| wrong role                                             | a student or admin login calls `/logout`, stores nothing, shows "for teachers"                                                                                                                                 |
| reload                                                 | with a stored refresh token the session comes back through `/refresh`; a restored non-teacher session is logged out                                                                                            |
| one refresh at a time                                  | two parallel `401`s trigger one `/refresh` call; `/login` and `/refresh` are not retried                                                                                                                       |
| refresh fails                                          | the Login screen is shown and the stored token is removed                                                                                                                                                      |
| logout                                                 | calls `/logout`, clears `sessionStorage` and memory, even if the call fails                                                                                                                                    |
| late 401                                               | a 401 that arrives after another call already refreshed uses the new token and does not rotate again                                                                                                           |
| logout during refresh                                  | a refresh still running when the teacher logs out cannot bring the session back; the token it issued is revoked                                                                                                |
| contrast                                               | every text token on its background reaches WCAG AA (4.5:1), read from `src/index.css`                                                                                                                          |
| not JSON                                               | a 200 that is not JSON, or a 204 from a route that must answer with JSON, is an error and stores nothing                                                                                                       |
| profile fails                                          | if `/me` fails right after login, the tokens are removed and `/logout` is called                                                                                                                               |
| blocked storage                                        | when the browser blocks `sessionStorage`, the session falls back to memory instead of crashing                                                                                                                 |
| StrictMode                                             | React's double effect in development restores the session with one `/refresh` call                                                                                                                             |
| attendance                                             | list with Start / Show QR; start → `POST` and QR; new code after `expires_in`; counts refresh; End → `close`; `session_closed` → final count; `session_already_open` → open one; `503` alert; `?session=` kept |
| warnings                                               | rows with name, course, attendance, reason and AI / standard badge; tab in the menu; empty → "No warnings" without a names call; `503` alert and Try again; people-service down → list without names           |
| postJson                                               | JSON body, one refresh on `401`, problem+json `type` on errors                                                                                                                                                 |

CI (decision 023) runs `npm ci`, `npm run typecheck` and `npm test` in this folder, so
`package.json` must define the scripts `typecheck` (`tsc --noEmit`) and `test` (Vitest), and
`package-lock.json` is committed. The image is built from the `Dockerfile` here.

`deploy/tests/test_web_uis.py` (all role UIs) also reads `nginx.conf` and `security-headers.conf` (no
proxy, `404` for every `/api` path, headers on every answer with `always`) and checks the chart:
carbon-aware without placement fields, HTTPS-only Ingress whose host is in the gateway's `hosts`,
no secrets, non-root. The `/api` routes themselves are tested in `test_gateway.py`. `npm run typecheck` (`tsc --noEmit`) and
`npx prettier --check .` must be clean.

## Done when (tested locally before merge)

1. `make deploy SERVICE=teacher-ui`: 2 pods `Ready`; `https://teacher.localhost:8443` shows the
   login page; `http://teacher.localhost:8080` redirects there.
2. A wrong password shows the error; a student account is refused; a teacher account shows
   "Logged in as …"; a reload keeps the login; "Log out" returns to the login page.
3. Through the gateway (`curl -k --resolve teacher.localhost:8443:127.0.0.1 ...`):
   `POST /api/auth/login` reaches auth-service, `/api/auth/users` gives `404`.
4. **Region move** with the region-scheduler: a request loop against the UI shows 0 failed
   requests.
5. All tests pass; `tsc`, `prettier` and `helm lint` are clean; checked on Linux, macOS and
   Windows (CLAUDE.md portability rule).

## Trade-offs

- Any script running in the page can read `sessionStorage` (XSS). The app renders no
  user-supplied HTML.
- No `/metrics`: Prometheus cannot see the UI; only Kubernetes probes do.
- The certificate is self-signed (decision 025): the browser warns once per host.

## Demo mode

[Decision 053](../../docs/decisions/053-guided-demo-tours.md). **Enter demo** in the top bar starts a short guided tour for the presentation: your classes, Start check-in, the changing QR code, who is present, adding a class, and the AI warnings with the LLM reason. Each
**Next** opens a page and highlights one part with a small box; **Exit demo** or Esc ends it. The
tour is shared by the three UIs (`src/components/DemoTour.tsx`); the steps of this UI are in
`src/pages/demo.ts`. See also [demo mode](../demo/README.md).
