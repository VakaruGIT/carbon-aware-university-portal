# 025. Gateway: Traefik Ingress routes `/api/<service>`, HTTPS at the edge

- Status: Accepted; `/api/class` renamed by [029](029-schedule-service.md), phone hosts added by [040](040-student-check-in-page.md), admin-host routes added by [043](043-admin-ui.md) and [046](046-admin-edits-users.md), certificate by [054](054-local-certificates-mkcert.md)
- Date: 2026-11-02

## Context

Roadmap step 16. The portal has three APIs (auth-service, people-service, class-service) and
the first UI (teacher-ui). Today:

- **Only auth-service is reachable from the browser**, through the teacher-ui's own nginx proxy
  (decision 022, marked "removed when the gateway exists"). people-service and class-service
  have no outside route, so no UI can use them. A second and third UI would each copy the proxy.
- **No TLS.** The password and both tokens cross plain HTTP between the browser and the
  Ingress. Decisions 012, 019 and 022 all list this as an open gap.
- **No limit on login guesses.** Decision 019: "a limit belongs in the gateway".
- Decision 017: services serve `/students`, `/classes`, … and do not know a prefix; "the gateway
  adds `/api/<service>`".
- k3s already runs **Traefik** as its Ingress controller; the k3d load balancer maps
  `127.0.0.1:8080 → 80` and `127.0.0.1:8443 → 443` (deploy/k3d/README.md).

## Decision

**A new Helm chart `deploy/helm/gateway/` holds the whole outside map of the portal APIs:**
Ingress objects for the routes, Traefik `Middleware` objects, and one Traefik `IngressRoute` for
the HTTP redirect, all on the Traefik of k3s. It has no image and no pods of its own.

- **Routes (allow-list).** `/api/<service>` uses the service name without `-service`. The
  prefix is stripped (Traefik `stripPrefix`), so the services stay unchanged:

  | Outside path                                              | Goes to                    |
  | --------------------------------------------------------- | -------------------------- |
  | `/api/auth/login`, `/refresh`, `/logout`, `/me` (exact)   | auth-service `/login`, …   |
  | `/api/people/students…`, `/api/people/teachers…` (prefix) | people-service `/students` |
  | `/api/class/classes…`, `/api/class/rooms…` (prefix)       | class-service `/classes`   |

  Nothing else is routed: `/health`, `/ready`, `/metrics`, `/docs`, `/openapi.json` and
  `/.well-known/jwks.json` stay inside the cluster. A new public route (for example the admin
  routes for the Admin UI) is one more line in the gateway chart, added by the step that needs it.

- **Same origin, no CORS.** The `/api/*` routes are attached to every UI host
  (`teacher.localhost` now; `student.localhost` and `admin.localhost` are added by steps 19–20).
  The browser calls `/api/...` on the page's own origin. No service sets CORS headers.

- **HTTPS at the edge.** Every UI host is served on `https://<host>.localhost:8443` with
  Traefik's **built-in self-signed certificate**: the UI and `/api` Ingresses listen on the
  `websecure` entry point only, with `router.tls: "true"` and no Secret. On `http://…:8080` one
  `IngressRoute` per chart catches the UI hosts and a `redirectScheme` middleware answers with a
  permanent redirect to `https://<host>:8443` (`301`; `308` for `POST` and other methods). It ends
  at Traefik's built-in `noop@internal` service, so it needs no backend. Inside the cluster
  traffic stays plain HTTP (decision 012).

- **Login limit.** A Traefik `rateLimit` middleware on `/api/auth/login`: 10 requests per minute
  one bucket **per UI host** (`sourceCriterion.requestHost`), burst 5 (up to 5 at once, then one
  every 6 s); above that the gateway answers `429`. Not per source IP: k3d's load balancer sends
  each request through one of the 4 nodes, so Traefik sees 4 node IPs and a per-IP limit would
  allow 4 times as much (measured: 40 of 50 quick logins passed with burst 10). Burst 5, because
  each login costs auth-service one argon2 hash of 64 MiB: 15 parallel logins got an auth-service
  pod killed for memory (384 MiB limit) in the live test.

- **Headers and size.** All `/api/*` answers get `Cache-Control: no-store` and
  `X-Content-Type-Options: nosniff` (they carry tokens and personal data). Request bodies above
  64 KiB are refused with `413` (Traefik `buffering`).

- **teacher-ui changes** (in the same step, it is the gateway's first user):
  - its nginx proxy for `/api/auth/*` is removed; nginx answers `404` for any `/api/` path that
    reaches it (an unknown API path must not return the React page with `200`);
  - its Ingress listens on HTTPS only (`websecure`, `router.tls`); its host is in the gateway's
    host list, so plain HTTP is redirected;
  - the React code does not change: it already calls `/api/auth/...` on its own origin.

- **Deploy.** `make up` installs the gateway chart after monitoring and before the services
  (`make gateway-up` alone after a change).
  The `Ready.` line and the READMEs show the `https://…:8443` addresses.

- **Out of scope:** Traefik's own Prometheus metrics in Grafana, HTTPS for `demo.localhost` and
  `grafana.localhost` (later: HTTPS-only Ingress plus their host in the redirect), a trusted
  certificate, `/v1` versioning.

## Why

- **Traefik of k3s, not a new gateway (nginx-ingress, Kong, Envoy Gateway).** It is already
  running and already serves `demo`, `teacher` and `grafana`. Its middlewares cover everything
  we need (strip prefix, redirect, rate limit, headers, body size). A second controller means a
  new chart, more memory on a 16 GB laptop (N12) and a new tool (CLAUDE.md: "no new tool
  without a decision"), for no feature we use.
- **One gateway chart, not an Ingress in every service chart.** The outside map is one file: easy
  to review ("is `/metrics` exposed anywhere?"), easy to test, and the services' charts stay
  unaware of outside paths, like their code (decision 017).
- **Allow-list, not `/api/<service>/*`.** A full prefix would expose `/metrics`, `/docs` and the
  JWKS of every service. Listing the public routes keeps the rule from decision 022: only what a
  UI needs is reachable.
- **API under each UI host, not a separate `api.localhost`.** A separate host is another origin,
  so every service would need CORS (and the preflight requests that come with it). Same origin
  needs nothing.
- **Traefik's self-signed certificate, not mkcert or cert-manager.** It needs no install, works
  the same on Linux, macOS and Windows, and no key lives in the repo or in a Secret we manage.
  The cost is one browser warning per host. mkcert removes the warning but every team member must
  install it and trust a local CA on each OS; cert-manager is one more chart and CRDs for a single
  self-signed certificate.
- **No HSTS.** HSTS would make the browser refuse plain HTTP for `*.localhost` for months, also
  for other local projects. The `308` redirect is enough on a PC-only port.
- **Rate limit in the gateway, not in auth-service.** It stops guesses before they cost an
  argon2 hash (decision 019), and the same middleware can protect future routes.
- **Region moves.** The Ingress points to a Kubernetes Service, not a pod; when the
  region-scheduler moves pods between regions, the URL stays the same (N3, 0 failed requests).

## Trade-offs

- The browser shows a certificate warning once per host; `curl` needs `-k`. A trusted local
  certificate (mkcert) can replace it later with a new decision.
- The login limit counts all clients of a host together: one person guessing passwords also
  blocks the others for a minute. On a PC-only port that is one user; on a real network it would
  need the real client IP (Traefik `ipStrategy` behind a load balancer that keeps it).
- A UI host must be listed in two places: its own chart (HTTPS-only Ingress) and the gateway's
  `hosts` (the `/api` routes and the HTTP redirect). A chart test checks both lists match.
- The redirect is a Traefik `IngressRoute`, not a standard Ingress: a standard Ingress cannot
  redirect without a backend Service. It only runs on Traefik, like the middlewares already do.
- The gateway has no `/metrics` in Grafana yet; Traefik exposes them, scraping is a later step.
- A new public API route is a change in two places (the service and the gateway chart). That is
  intended: going public is a decision, not a side effect.
- `demo.localhost` and `grafana.localhost` stay reachable over plain HTTP on `:8080` (Grafana's
  login included) until a later step adds the redirect there too.
