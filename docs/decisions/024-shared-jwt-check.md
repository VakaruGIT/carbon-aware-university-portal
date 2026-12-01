# 024. Shared JWT check: `auth.py` in people-service and class-service

- Status: Accepted; student reads changed by [036](036-students-read-own-data.md), class-service parts by [030](030-one-seed.md) and [032](032-schedule-on-courses.md), background-job login added by [042](042-anomaly-service.md), people and schedule writes narrowed by [050](050-teachers-write-own-classes.md)
- Date: 2026-10-27

## Context

Roadmap step 21. Decision 019 describes how other services verify the access token of
auth-service (`auth.py`, JWKS, RS256, `require_role`), but leaves open what each route needs.
Today people-service and class-service have no login: anyone inside the cluster can write
(decisions 021 and the people-service README). Open points that 019 does not answer:

- which role may call which route;
- how class-service calls people-service (`GET /teachers/{id}` on every class write) once
  people-service needs a token;
- what the Swagger UI (`/docs`) does;
- how the seed Jobs work (the class-service seed lists the teachers of people-service).

## Decision

**Both services get the same `auth.py`** (copied, not a shared package, as decisions 017 and
019 say) and protect every data route with it. Only `/health`, `/ready` and `/metrics` stay
open (Kubernetes and Prometheus send no token; decision 017, CLAUDE.md rule 3).

### What `auth.py` does

- Reads `Authorization: Bearer <token>`. Dependency `require_role(Role.TEACHER, Role.ADMIN)`
  returns the caller (`Principal`: `user_id`, `role`, `person_id`); `require_login()` accepts
  any role.
- Gets the public key from `GET /.well-known/jwks.json` of auth-service (`AUTH_SERVICE_URL`,
  default `http://auth-service:8000`, timeout `AUTH_TIMEOUT` 2 s) with a small cache of its own
  (`httpx` and PyJWT's `RSAAlgorithm`), keyed by the `kid` in the token header. The cache is
  not time-limited: a token is checked without a network call as long as its `kid` is known.
  An unknown `kid` triggers one new fetch (key rotation, decision 019), but at most one per
  30 s; after a failed fetch with no key cached, the next try waits 5 s. While the last fetch has
  failed, an unknown `kid` gets `503`, not `401`: it may be a new key we could not fetch. `PyJWKClient` is not
  used: it refetches on every unknown `kid` (chosen by the sender of the token) and has a 30 s
  default timeout, so a flood of bad tokens would flood auth-service and exhaust the threads.
- Accepts only `RS256`, whatever the token header says. Checks signature, `exp`, `iss`
  (`auth-service`), `aud` (`carbon-portal`) and the presence of `sub`, `role`, `iat`, `exp`.
  A token without `kid`, with an unknown `role` value or a `sub` that is not a UUID is bad.
- Answers: no header, malformed or expired token, bad signature, wrong `iss` or `aud` →
  `401 unauthorized` with `WWW-Authenticate: Bearer`; valid token, role not allowed →
  `403 forbidden`; the public key cannot be fetched (auth-service down, key not cached) →
  `503 service_unavailable` (also when the JWKS answer is a 5xx or not valid: key problems are
  checked first and never become `401`). Errors use the `problem+json` body of decision 017.
  One message per status: a response never says _why_ a token was bad (expired and forged look
  the same), and a token is never logged or put in an error.
- The `Role` enum is a copy of the one in auth-service (decision 017: known categories get a
  type).

### Who may do what

| Service        | Routes                   | `student` | `teacher` | `admin` |
| -------------- | ------------------------ | --------- | --------- | ------- |
| people-service | `GET` students, teachers | yes       | yes       | yes     |
| people-service | `POST/PATCH/DELETE`      | no        | yes       | yes     |
| class-service  | `GET` rooms, classes     | yes       | yes       | yes     |
| class-service  | `POST/PATCH/DELETE`      | no        | yes       | yes     |

Reads need any valid login; writes need `teacher` or `admin`. This is the rule the
people-service README already promised. Finer rules (a teacher changes only their own
classes, a student reads only their own record) need `person_id` and are a later decision.

### class-service calls people-service with the caller's token

`check_teacher` copies the `Authorization` header of the request that triggered it. If
people-service answers `401` (the token ran out between the two checks), class-service answers
`401` too, so the UI asks for a new login instead of retrying. No
service account, no extra secret, no token-refresh code. The check then runs with the rights
of the caller, who is already a teacher or admin (the write route requires it) and may read
people-service. The 2 s timeout and the `422` / `503` mapping of decision 021 stay.

### Seed Jobs

- **people-service seed** talks only to its own database: unchanged.
- **class-service seed** needs the teacher list of people-service, which now needs a token.
  The Job logs in to auth-service (`POST /login`) as the first admin, using the Secret
  `auth-admin` (created by `make auth-up`, decision 019), and sends that access token to
  people-service. If auth-service or people-service is not reachable, or the Secret is
  missing, or the answers are not what is expected, the classes are skipped and the Job still
  exits 0 (rooms are still seeded), as when people-service is down today. The chart mounts the
  Secret as environment variables (`AUTH_ADMIN_EMAIL`, `AUTH_ADMIN_PASSWORD`) in the Job
  only, never in the service pods, with `optional: true` so a missing Secret skips the classes
  instead of blocking the release.

### Swagger UI

The OpenAPI schema declares an HTTP bearer scheme (`HTTPBearer`), so `/docs` shows the
**Authorize** button: paste an access token from `POST /login` of auth-service and "Try it
out" works. No password form (that needs the OAuth2 password flow against a token URL on
another service, which the gateway of roadmap 16 can offer later). `/docs` itself stays
open, as does `/openapi.json`; they describe routes and fields only, and the schema examples
use invented values, no real e-mail.

### Tests (vital paths only)

Per service: no token → `401`; expired token → `401`; wrong `aud`, wrong `iss` → `401`; a
token signed with another key → `401`; a token with `alg` `none` or `HS256` → `401`; student
on a write route → `403`; teacher on a write route → success; auth-service down while the key
is not cached → `503`; key cached, auth-service then down → still works; `/health` and
`/metrics` need no token. class-service: the token is forwarded to people-service; seed with
a login failure skips the classes. The tests create their own RSA key pair and serve it
as a JWKS through a mock transport: no cluster, no internet (testing rules).

## Why

- **Copy `auth.py`, not a shared package.** Same reason as `errors.py` (017, 019): a package
  needs a registry or a path dependency in every Docker build, for ~80 lines that change
  rarely.
- **Reads for every login, writes for teacher and admin.** It is the simplest rule that
  closes the hole (anonymous writes) and keeps the Student UI (roadmap 19) free to show
  timetables and people. Stricter read rules can be added per route later without changing
  `auth.py`.
- **Forward the caller's token, not a service account.** A service account is a new user,
  a new secret and refresh logic, to solve a problem that does not exist: the caller of
  every route that triggers the check is already allowed to read teachers. If a background
  job without a caller ever needs people-service, it gets a service account then (new
  decision).
- **The seed logs in as admin, not an open `GET /teachers`.** Leaving one read route open
  just for the seed would be a hole for everyone in the cluster. The `auth-admin` Secret
  already exists, and the seed is a one-shot Job, so one login is cheap.
- **Bearer scheme in Swagger, not a login form.** A form would need `/docs` of one service
  to call another service's login route (CORS, proxying). Pasting a token is enough for
  testing, and the UIs do the real login.
- **`503` when the key is missing, not `401`.** The caller did nothing wrong; a `401` would
  make a UI log the user out and send them to the login page while auth-service is down.

## Trade-offs

- A token of a deleted or logged-out user works until it expires (at most 15 min); a role
  change shows up in the next token (decision 019).
- A `teacher` can change any class and any person, not only their own. Accepted for the MVP.
- Forwarding the token means class-service sees and passes on the caller's credentials;
  the traffic is plain HTTP inside the cluster until the gateway adds TLS (decision 012).
- Two copies of `auth.py` can drift. The tests of both services check the same cases, and
  the attendance and alarm services will copy the same file.
- The class-service Job holds the admin password in its environment while it runs.
- Without auth-service, the Swagger "Authorize" button has no token to paste; it gives no
  way to log in from `/docs` itself.
- Seeded classes depend on auth-service being up when the Job runs; otherwise they appear
  after the next `helm upgrade`.
- Every student can read the name and e-mail of every student and teacher. Fix later with a
  per-person rule using `person_id`.
- The seed logs in with the password in Secret `auth-admin`. If that admin changes the
  password in auth-service, the Secret is stale, the login gives `401` and the classes are
  skipped silently (a warning is logged). Accepted for the demo; a dedicated seed account
  would need its own decision.
- On a fresh install the migration hook runs before auth-service and people-service answer,
  so the classes appear after the next `helm upgrade`, or install auth-service and
  people-service first (`make auth-up`, then people-service, then class-service).
- The forwarded token is passed only as the header value inside `check_teacher` and is never
  logged; a test checks that a failing check logs no token.
- The key cache has no maximum age. If a signing key leaks and auth-service rotates it, pods
  accept tokens of the old key until an unknown `kid` forces a fetch or the pod restarts:
  revoking a key means restarting people-service and class-service.
- After any fetch, a valid token with a _new_ `kid` gets `401` for up to 30 s (the throttle
  cannot tell it from a junk `kid`). Only around a key rotation.
- No `typ` check (RFC 8725): auth-service signs only access tokens with this key today. If it
  ever signs other JWTs, add `typ: at+jwt` and check it here (new decision).
- One `aud` (`carbon-portal`) for all services: a token for people-service is valid for
  class-service and later services.
- No clock leeway: a token with `iat` in the future is refused. Fine on one host (k3d).
- With two `Authorization` headers the first wins; the gateway (roadmap 16) must send one.
- The JWKS answer is limited to 64 KB and about 2x the timeout in total; an empty key list
  counts as a failed fetch and keeps the old keys.
