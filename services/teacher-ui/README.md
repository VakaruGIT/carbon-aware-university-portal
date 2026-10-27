# teacher-ui

Roadmap step 18. Decisions: [022 — Teacher UI](../../docs/decisions/022-teacher-ui.md),
[019 — auth-service](../../docs/decisions/019-auth-service-jwt.md),
[012 — HTTP/REST between services](../../docs/decisions/012-http-rest-between-services.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md).
Spec: P4 in [spec.md](../../docs/spec.md). Talks to [auth-service](../auth-service/README.md).

The **web UI for teachers**: log in, see "Logged in as …", log out. Nothing else yet; the
pages to manage classes and rooms come later ("Richer UIs" in the roadmap). It is the first of
three role UIs; the Student UI and Admin UI (steps 19–20) copy its structure.

A static React app served by nginx, so it is stateless: **carbon-aware**, moved between
regions by the region-scheduler, 2 replicas.

> Status: implemented. Automated tests pass; live-tested on Linux in k3d and Chrome on 2026-10-27: teacher login, student refused, reload keeps the login, logout, proxy allow-list, security headers, and a west → south region move with 0 of 3328 requests failed. macOS and Windows are untested.

## Screens and flow

| Screen | When                                       | What it shows                                          |
| ------ | ------------------------------------------ | ------------------------------------------------------ |
| Login  | no session                                 | e-mail, password, "Log in"; an error text on failure   |
| Me     | logged in as a `teacher`                   | "Logged in as `<email>` · teacher", a "Log out" button |
| Denied | login worked but the role is not `teacher` | "This portal is for teachers." and the login form      |

1. **Log in:** `POST /api/auth/login` with e-mail and password. `401` → "Wrong e-mail or
   password" (the same text for both, as auth-service). Other errors → "Try again later".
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

Tokens: access token in memory only; refresh token in `sessionStorage` (never `localStorage`,
never a cookie). The role is a TypeScript union `Role = "student" | "teacher" | "admin"`.
Details and reasons: decision 022.

## How it reaches auth-service

The browser only talks to the UI's own origin. nginx forwards the rest:

| Path                                            | Served by                                                     |
| ----------------------------------------------- | ------------------------------------------------------------- |
| `/`                                             | the built React app; unknown paths return `index.html` (SPA)  |
| `/api/auth/login`, `/refresh`, `/logout`, `/me` | proxied to `http://auth-service:8000/<name>` (prefix removed) |
| `/api/auth` and other `/api/auth/*`             | `404` (admin `/users`, `/docs`, `/metrics` stay unreachable)  |
| `/assets/*`                                     | the built files; a missing one is `404`, not the app page     |
| `/health`                                       | nginx answers `200 ok` (Kubernetes liveness and readiness)    |

On every answer nginx sends `Content-Security-Policy: default-src 'self'; frame-ancestors 'none';
base-uri 'self'; form-action 'self'`, `X-Frame-Options: DENY` and `X-Content-Type-Options:
nosniff` (file `security-headers.conf`, included in each location). The answers that carry tokens
also send `Cache-Control: no-store`.

No `/metrics`: UIs are exempt from rule 3's metrics endpoint (decision 022). When the gateway
(roadmap 16) routes `/api/auth`, the proxy block is removed.

## Configuration

The image has no runtime settings. The address of auth-service (`http://auth-service:8000`) is
written in `nginx.conf`; changing it means rebuilding the image. The chart has these values:

| Setting        | Default             | Meaning                                           |
| -------------- | ------------------- | ------------------------------------------------- |
| `ingress.host` | `teacher.localhost` | `http://teacher.localhost:8080` (Traefik ingress) |
| `replicas`     | `2`                 | one pod can move while the other serves           |
| `resources`    | 20m CPU / 32Mi      | small; limit 128Mi                                |

No secrets in the image or the chart: the UI holds no password or key. The pods run as the
nginx user (uid 101) with a read-only filesystem; only `/tmp` is writable (pid and temp files).

## Run it

```sh
make auth-up                          # auth-service and its first admin (needs make postgres-up)
make deploy SERVICE=teacher-ui        # builds the image, loads it into k3d, installs the chart
# then open http://teacher.localhost:8080
```

**A teacher login does not exist yet.** An admin creates it in the auth-service Swagger
(`kubectl -n carbon-portal port-forward svc/auth-service 8003:8000`, then
`http://localhost:8003/docs`): log in as the first admin (`make auth-admin-password` prints the
password), authorize with the access token, then `POST /users` with
`{"email": "...", "password": "at least 10 characters", "role": "teacher", "person_id": "<id of a teacher in people-service>"}`.

Local development without Kubernetes: `npm ci && npm run dev` in this folder; Vite proxies
`/api/auth` to a port-forwarded auth-service (`vite.config.ts`).

## Code layout

```text
services/teacher-ui/
  Dockerfile  .dockerignore  nginx.conf  security-headers.conf  package.json  package-lock.json
  tsconfig.json  vite.config.ts  index.html
  src/
    main.tsx  App.tsx  index.css # picks the screen from the session state
    messages.ts                  # the texts shown for failed logins
    auth/types.ts                # Role, TokenPair, Me
    auth/api.ts                  # fetch calls to /api/auth, problem+json errors
    auth/session.ts              # tokens: access in memory, refresh in sessionStorage
    pages/Login.tsx  pages/Me.tsx
  tests/                         # Vitest, fetch mocked
```

## Why

- **Why an nginx proxy and not CORS or the gateway?** Decision 022: no change to
  auth-service, no wait for step 16, removed when the gateway arrives.
- **Why is the refresh token in `sessionStorage`?** A reload keeps the teacher logged in and
  closing the tab ends the session. Memory only would log out on every reload.
- **Why does the UI refuse students and admins?** One UI per role. It is a convenience; the
  APIs still check the role in the token.
- **Why no `/metrics`?** nginx has no Prometheus endpoint without an extra container.

## Tests

`npm test` in this folder (Vitest + Testing Library). Vital paths only; `fetch` is mocked, no
network and no cluster.

| Test                  | Checks                                                                                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------- |
| login stores tokens   | the refresh token is in `sessionStorage`, not in `localStorage`; the access token only in memory                    |
| wrong password        | shows the error text, stores nothing                                                                                |
| wrong role            | a student or admin login calls `/logout`, stores nothing, shows "for teachers"                                      |
| reload                | with a stored refresh token the session comes back through `/refresh`; a restored non-teacher session is logged out |
| one refresh at a time | two parallel `401`s trigger one `/refresh` call; `/login` and `/refresh` are not retried                            |
| refresh fails         | the Login screen is shown and the stored token is removed                                                           |
| logout                | calls `/logout`, clears `sessionStorage` and memory, even if the call fails                                         |
| late 401              | a 401 that arrives after another call already refreshed uses the new token and does not rotate again                |
| logout during refresh | a refresh still running when the teacher logs out cannot bring the session back; the token it issued is revoked     |
| not JSON              | a 200 that is not JSON, or a 204 from a route that must answer with JSON, is an error and stores nothing            |
| profile fails         | if `/me` fails right after login, the tokens are removed and `/logout` is called                                    |
| blocked storage       | when the browser blocks `sessionStorage`, the session falls back to memory instead of crashing                      |
| StrictMode            | React's double effect in development restores the session with one `/refresh` call                                  |

CI (decision 023) runs `npm ci`, `npm run typecheck` and `npm test` in this folder, so
`package.json` must define the scripts `typecheck` (`tsc --noEmit`) and `test` (Vitest), and
`package-lock.json` is committed. The image is built from the `Dockerfile` here.

`deploy/tests/test_teacher_ui.py` also reads `nginx.conf` and `security-headers.conf` (the four routes only, headers on every answer with `always`, `no-store` for token answers, `404` for the rest) and checks the chart: carbon-aware without placement fields, the proxy target is
`auth-service`, only `/login`, `/refresh`, `/logout`, `/me` are proxied, the security headers
are set, no secrets, non-root. `npm run typecheck` (`tsc --noEmit`) and
`npx prettier --check .` must be clean.

## Done when (tested locally before merge)

1. `make deploy SERVICE=teacher-ui`: 2 pods `Ready`; `http://teacher.localhost:8080` shows the
   login page.
2. A wrong password shows the error; a student account is refused; a teacher account shows
   "Logged in as …"; a reload keeps the login; "Log out" returns to the login page.
3. `curl -s -X POST -H "Host: teacher.localhost" http://127.0.0.1:8080/api/auth/login ...` reaches
   auth-service, and the same call for `/api/auth/users` gives `404`.
4. **Region move** with the region-scheduler: a request loop against the UI shows 0 failed
   requests.
5. All tests pass; `tsc`, `prettier` and `helm lint` are clean; checked on Linux (macOS and
   Windows to be confirmed, CLAUDE.md portability rule).

## Trade-offs

- Any script running in the page can read `sessionStorage` (XSS). The app renders no
  user-supplied HTML.
- The proxy and the name `auth-service` are temporary (gateway, step 16).
- No `/metrics`: Prometheus cannot see the UI; only Kubernetes probes do.
- Plain HTTP until the gateway adds TLS (decision 019).
- nginx resolves `auth-service` when it starts, so the UI pod restarts until the Service
  `auth-service` exists: deploy auth-service first (`make auth-up`).
