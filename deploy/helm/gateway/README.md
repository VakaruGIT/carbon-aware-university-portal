# gateway

The one entry point of the portal APIs ([decision 025](../../../docs/decisions/025-gateway.md)).
It runs on the **Traefik that k3s already ships**: this chart holds only routing rules, no image
and no pods.

```
browser  https://teacher.localhost:8443/api/people/students
   │  HTTPS, Traefik's self-signed certificate
   ▼
Traefik ── Ingress gateway-api ── middlewares: body limit, headers, strip /api/people
   │  plain HTTP inside the cluster
   ▼
people-service  GET /students
```

## What is in the chart

| Object                   | Kind         | Job                                                          |
| ------------------------ | ------------ | ------------------------------------------------------------ |
| `gateway-api`            | Ingress      | the public routes, HTTPS only, on every UI host              |
| `gateway-login`          | Ingress      | `/api/auth/login` alone, so only it gets the rate limit      |
| `gateway-https-redirect` | IngressRoute | `http://<ui host>:8080/…` → `https://<ui host>:8443/…`       |
| `gateway-strip-prefix`   | Middleware   | cuts `/api/<name>`: services know no prefix (decision 017)   |
| `gateway-api-headers`    | Middleware   | `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` |
| `gateway-body-limit`     | Middleware   | bodies above 64 KiB → `413`                                  |
| `gateway-login-limit`    | Middleware   | per host: 5 logins at once, then one every 6 s → else `429`  |
| `gateway-https-redirect` | Middleware   | permanent redirect to `https` on port `8443`                 |

## Public routes

| Outside path                                                                                                                                           | Service sees         | Service            |
| ------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------- | ------------------ |
| `/api/auth/login`, `/refresh`, `/logout`, `/me`                                                                                                        | `/login`, …          | auth-service       |
| `/api/people/students[/…]`, `/api/people/teachers…`                                                                                                    | `/students[/…]`, …   | people-service     |
| `/api/schedule/classes[/…]`, `/rooms…`, `/holidays…`                                                                                                   | `/classes[/…]`, …    | schedule-service   |
| `/api/curriculum/programmes[/…]`, `/subjects…`, `/semesters…`, `/courses…`, `/programme-enrolments…`, `/course-enrolments…`, `/students/{id}/overview` | `/programmes[/…]`, … | curriculum-service |
| `/api/attendance/sessions[/…]`, `/api/attendance/check-ins…` (decision 038)                                                                            | `/sessions[/…]`, …   | attendance-service |
| `/api/anomaly/warnings`, `/api/anomaly/runs` (decision 042)                                                                                            | `/warnings`, `/runs` | anomaly-service    |

Everything else is **not routed**. `/health`, `/ready`, `/metrics`, `/docs`, `/openapi.json` and
`/.well-known/jwks.json` of every service stay inside the cluster. An unknown `/api/…` path
reaches the UI's nginx, which answers `404`.

**Admin only** (decisions [043](../../../docs/decisions/043-admin-ui.md),
[046](../../../docs/decisions/046-admin-edits-users.md)): `/api/auth/users` and
`/api/auth/users/{id}` (list, create, change, delete) are routed on `admin.localhost` only, by
their own Ingress `gateway-admin` (`adminHost`, `adminApis` in `values.yaml`).

## Use

```bash
make gateway-up        # install or update (make up does it before the services)
```

Open `https://teacher.localhost:8443`. The browser warns once about the certificate (self-signed,
see "Why" below); accept it for this host, or remove the warning with a trusted certificate:

```bash
make certs             # needs mkcert (docs/setup.md); FORCE=1 replaces the certificate
```

`make up` creates it too when mkcert and its CA are ready, and otherwise prints a hint and continues
([decision 054](../../../docs/decisions/054-local-certificates-mkcert.md)). Back to the self-signed
one: `kubectl -n carbon-portal delete secret portal-tls`, then `make gateway-up`. Never share
mkcert's `rootCA-key.pem`.

Checked with real mkcert on Windows only (2026-12-01). Still untested: macOS and Linux.

Check by hand (Git Bash, macOS, Linux; `-k` accepts the self-signed certificate, `--resolve`
because not every OS resolves `*.localhost`):

```bash
H=teacher.localhost
R="--resolve $H:8443:127.0.0.1 --resolve $H:8080:127.0.0.1"
curl -s -o /dev/null -w "%{http_code} %{redirect_url}\n" $R http://$H:8080/        # 301 https://…:8443/
curl -sk -o /dev/null -w "%{http_code}\n" $R https://$H:8443/api/people/students   # 401 (no token)
curl -sk -o /dev/null -w "%{http_code}\n" $R https://$H:8443/api/people/metrics    # 404
```

## Change it

- **Phone test mode** (decision 040): `extraHosts` (empty by default) adds host names such as
  `teacher.192-168-1-23.sslip.io` with the same routes and redirect. Only `make phone` sets it;
  `make phone-off` empties it again. Steps: [docs/testing-check-in.md](../../../docs/testing-check-in.md).

- **New public route:** add the path under `apis` in `values.yaml` **and** in `PUBLIC_ROUTES` of
  `deploy/tests/test_gateway.py`. Going public is a decision, so it is two edits on purpose.
- **New UI host**: add it to `hosts` here, give the UI's own Ingress the
  HTTPS-only annotations (see the teacher-ui chart), and add it to `UI_HOSTS` in `test_gateway.py` and `UIS` in `test_web_uis.py`.

## Why

- **Why Traefik and not a separate gateway?** k3s already runs it and it already serves the demo,
  teacher and Grafana pages. Its middlewares do all we need; a second controller would cost memory
  and a new tool.
- **Why an allow-list and not `/api/<service>/*`?** A full prefix would also publish `/metrics`,
  `/docs` and the signing keys of every service.
- **Why are the API routes on the UI host and not on `api.localhost`?** Same origin: the browser
  needs no CORS, so no service has to send CORS headers.
- **Why a self-signed certificate?** Nothing to install, same on Linux, macOS and Windows, no key
  in the repo. The price is one browser warning per host.
- **Why is mkcert optional, and why does `make up` not wait for it?** The portal works without it; a
  prompt would block scripts. `mkcert -install` changes the computer's trust store, so only
  `make certs` runs it.
- **Why `lookup` for the `TLSStore`?** It exists only together with its Secret, and every
  `make gateway-up` (also from CD) keeps it. A Helm value would be lost there.
- **Why is the redirect an `IngressRoute`?** A standard Ingress always needs a backend Service;
  the Traefik `IngressRoute` can end at the built-in `noop@internal`, because the redirect
  middleware answers before any service is called.
- **Why is login its own Ingress?** Traefik middlewares apply to a whole Ingress. A separate one
  limits `/login` without slowing down normal API calls.
- **Why no HSTS?** It would make the browser refuse plain HTTP for `*.localhost` for months, for
  every local project on the PC.
