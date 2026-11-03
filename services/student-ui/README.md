# student-ui

Roadmap step 19. Decisions: [026 — Student UI](../../docs/decisions/026-student-ui.md),
[022 — Teacher UI](../../docs/decisions/022-teacher-ui.md) (same stack and rules),
[025 — gateway](../../docs/decisions/025-gateway.md),
[019 — auth-service](../../docs/decisions/019-auth-service-jwt.md).
Spec: P4 in [spec.md](../../docs/spec.md).

The **web UI for students**: log in, see "Logged in as …", log out. Pages with the student's
classes come later ("Richer UIs" in the roadmap).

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

> Status: implemented. Automated tests pass; live-tested on Windows 11 (k3d, curl) on 2026-11-03: HTTPS and redirect, student login and `/me` through the gateway, hidden routes `404`, region move with 0 of 2973 requests failed. Not yet clicked through in a browser; Linux and macOS untested.

## Change it

- **Something every UI shares** (refresh, retry, a page, nginx, a dependency): change it in
  `teacher-ui` **and** here, the same way. `deploy/tests/test_web_uis.py` fails CI when a file
  differs (except `src/portal.ts`; in `package.json` and `package-lock.json` only the name and
  description may differ). For a dependency: `npm install <pkg>@<version>` in both folders.
- **Something only for students:** `src/portal.ts`. Anything bigger (a student-only page) needs
  a new decision, because it ends the "pure copy" rule of decision 026.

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
  equality test keeps the copies the same. Revisit after the Admin UI.
- **Why one `portal.ts`?** The difference between two UIs is one short file, easy to review and
  easy to copy for the Admin UI.

## Tests

`npm test` (Vitest, `fetch` mocked, no network): the same tests as the teacher-ui, run with the
student role from `portal.ts` (a student logs in; a teacher or admin is refused and logged out).
`npm run typecheck` and `npx prettier --check .` must be clean. `deploy/tests/test_web_uis.py`
checks the chart (carbon-aware, HTTPS only, host in the gateway, no secrets, non-root), the nginx
config and that this folder is still a copy of the teacher-ui.

## Done when (tested locally before merge)

1. `make deploy SERVICE=student-ui`: 2 pods `Ready`; `https://student.localhost:8443` shows the
   login page; `http://student.localhost:8080` redirects there.
2. A student account logs in and sees "Logged in as …"; a teacher account is refused; a reload
   keeps the login; "Log out" returns to the login page.
3. Region move: a request loop against the UI shows 0 failed requests.

## Trade-offs

- Two (later three) copies of the same code; a fix is made in each.
- The refresh token is readable by any script in the page (`sessionStorage`), as in the
  teacher-ui.
