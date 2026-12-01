# 022. Teacher UI: React + nginx, auth-service reached through the UI's own proxy

- Status: Accepted; the `/api/auth` proxy and the HTTP address are replaced by [025](025-gateway.md); student-ui keeps its login per [040](040-student-check-in-page.md)
- Date: 2026-10-27

## Context

Roadmap step 18, spec P4. The first UI of the portal is the Teacher UI: login, logout and a
page "logged in as …". It talks only to auth-service (decision 019: `/login`, `/refresh`,
`/logout`, `/me`). Still open:

- **How the browser reaches auth-service.** No service has an Ingress and none sets CORS. The
  gateway (roadmap 16) is another team member's step and not done yet.
- Which tools build and serve a small React app (CLAUDE.md: "no new tool without a decision").
- Where the UI keeps the tokens (decision 019 left this to the UIs) and what it does when a
  user who is not a teacher logs in.
- CLAUDE.md rule 3 asks every service for `GET /health` and `GET /metrics`.
- Decision 012 wants HTTPS at the ingress for traffic from outside the cluster; the gateway that
  adds it (roadmap 16) does not exist yet.

## Decision

**The Teacher UI is a static React app in `services/teacher-ui/`**, built once and served by
nginx. It is the first of three role UIs; the Student and Admin UIs (steps 19–20) will copy it.

- **Stack:** Vite + React + TypeScript. Tests: Vitest with Testing Library (no browser, no
  network). Checks: `tsc --noEmit` and prettier (already used). No ESLint for now.
- **Image:** multi-stage. Stage 1 `node:22.23.2-alpine` runs `npm ci` and `npm run build`; the same Node version is
  pinned in the `node` job of `ci.yml` and the two are kept equal by hand. Stage 2
  `nginxinc/nginx-unprivileged` (non-root, port 8080) holds only the built files and
  `nginx.conf`. Pinned versions. A `.dockerignore` keeps `node_modules`, `dist` and `.vite` out of
  the build context. The stack rule "`python:3.12-slim` base" is for Python services; a JS UI
  cannot use it, so this decision sets the node and nginx images instead.
- **Reaching auth-service:** nginx in the UI image forwards only `/api/auth/login`,
  `/refresh`, `/logout` and `/me` to `http://auth-service:8000/` (an allow-list; every other
  `/api/auth/*` path, such as `/users`, `/docs` and `/metrics`, answers `404`). The browser only
  talks to the UI's own origin, so no CORS is needed and the rest of auth-service is not
  exposed. When the gateway exists (step 16), it takes over the `/api/auth` route and this proxy
  is removed.
- **Access:** Ingress `teacher.localhost` on the k3s Traefik, like the demo page (decision
  016): `http://teacher.localhost:8080`, bound to `127.0.0.1`.
- **Tokens:** the access token lives only in memory. The refresh token lives in
  `sessionStorage` (a reload keeps the login, closing the tab ends it). Never `localStorage`,
  no cookies. On load the UI calls `/refresh` if a refresh token is stored; a `401` on a call
  is retried once after a refresh, then the UI shows the login page. Refresh tokens work once, so
  there is **one shared refresh in flight** at a time (parallel calls and React's double effect in
  development wait for the same answer), and `/login` and `/refresh` themselves are never
  retried. nginx sends `Content-Security-Policy: default-src 'self'; frame-ancestors 'none';
base-uri 'self'; form-action 'self'`, `X-Frame-Options: DENY` and
  `X-Content-Type-Options: nosniff` on every answer, so only the UI's own scripts run in the
  page and it cannot be framed. Answers that carry tokens also send `Cache-Control: no-store`.
- **Wrong role:** the `Role` type (`student` | `teacher` | `admin`) is a TypeScript union, not a
  plain string. If a valid login **or a restored session** (`/refresh`) returns a role other
  than `teacher`, the UI calls `/logout`, drops the tokens and shows "This portal is for
  teachers." The check in the UI is only a convenience; every API still checks the role itself.
- **Checked by CI** through decision 023: the folder commits `package-lock.json` and defines the
  npm scripts `typecheck` and `test`; the `Dockerfile` is built by the `image` job.
- **Placement:** stateless, `carbon-aware: "true"`, 2 replicas, no `affinity` (rules 5 and 6).
- **UIs and `/metrics`:** a UI serves `GET /health` but not `/metrics`. This is an exception
  to rule 3 for static web servers and applies to the Student and Admin UIs too (accepted by
  Andrei on 2026-10-27; spec N11 notes it).
- **CI:** not part of this decision. Checking and building folders with a `package.json` is
  its own step (roadmap 18a, decision 023), done **before** the code of this step, so CI checks
  the UI from its first commit.

## Why

- **Own proxy, not CORS on auth-service and not waiting for the gateway.** CORS means changing
  another person's service and exposing it. Waiting blocks this step on step 16. The proxy is
  eight lines of nginx, needs nothing from other services, and is removed when the gateway
  arrives.
- **nginx serving a build, not a Node server.** A static page needs no runtime. nginx-unprivileged
  is small, runs as non-root and fits the same security settings as the Python services.
- **Vite + React + TypeScript.** CLAUDE.md allows React for small UIs. Vite is the standard
  fast build, and TypeScript catches API-shape mistakes at build time. Vitest shares Vite's
  config, so there is one tool chain.
- **No ESLint yet.** `tsc` and prettier cover the real mistakes of a three-screen app. ESLint
  can be added by a new decision if the UIs grow.
- **Refresh token in `sessionStorage`, not memory only.** Memory only logs the teacher out on
  every reload. `localStorage` would keep the token after the browser closes. The app renders
  no user-supplied HTML, which limits the XSS risk of any browser storage.
- **Reject wrong roles in the UI.** One UI per role is the design; letting a student see a
  teacher UI as "logged in" would be confusing. It does not replace the server checks.
- **No `/metrics` for UIs.** nginx has no Prometheus endpoint without an exporter sidecar,
  which is a second container and image for a page of static files. Traffic still shows up in
  the gateway's metrics later.

## Trade-offs

- Any script that runs in the page can read `sessionStorage`. Accepted for the MVP.
- The proxy is temporary and the UI chart must know the name `auth-service`. Both change when
  the gateway arrives.
- nginx resolves the name `auth-service` when it starts, so the UI pods restart until that
  Service exists; deploy auth-service first. A resolver setup would remove this at the cost of
  more nginx configuration to get wrong.
- The UI exposes no `/metrics`, so Prometheus cannot see its requests or whether it is up
  (Kubernetes probes still do).
- TLS is not in place yet: the password and both tokens cross plain HTTP between the browser
  and the Ingress. This deviates from decision 012 (HTTPS at the ingress) until the gateway adds
  it; the Ingress port is bound to `127.0.0.1`, so only this PC can reach it (decision 019).
- The Ingress needs the k3d host port `127.0.0.1:8080`. Browsers resolve `*.localhost` to
  `127.0.0.1` themselves; `curl` and other tools may not on every OS, so the docs test with a
  `Host:` header on `127.0.0.1:8080`.
