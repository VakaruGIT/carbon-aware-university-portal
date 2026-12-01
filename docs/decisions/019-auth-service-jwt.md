# 019. auth-service: RS256 JWT access tokens, stored refresh tokens, argon2id

- Status: Accepted; the login rate limit is added by [025](025-gateway.md); `make passwords` prints the admin password
- Date: 2026-10-26

## Context

Roadmap step 14. The portal needs login with three roles (spec P1): `student`, `teacher`,
`admin`. people-service already runs without login and waits for tokens (its README);
class-service and the UIs follow. Decision 012 says every service verifies the user's JWT
itself, without calling auth-service on each request. Decision 013 gives auth-service its
own database `auth`. Still open: how tokens are signed, how long they live, how logout
works, how passwords are stored and how the first admin is created.

## Decision

**auth-service is a pure JSON API.** No HTML: the login pages live in the UIs (roadmap
18–20), which call it. It follows decisions 017 (API conventions) and 018 (SQLAlchemy,
Alembic, tests on a real PostgreSQL), like people-service.

### Tokens

| Token   | Format                                                       | Lifetime | Stored where                         |
| ------- | ------------------------------------------------------------ | -------- | ------------------------------------ |
| access  | **JWT signed with RS256** (private key only in auth-service) | 15 min   | nowhere (the UI keeps it in memory)  |
| refresh | random 32 bytes, opaque (not a JWT)                          | 7 days   | **SHA-256 hash** in `refresh_tokens` |

- Access token claims: `sub` (user id), `role`, `person_id` (or `null`), `iss`
  (`auth-service`), `aud` (`carbon-portal`), `iat`, `exp`, and `kid` in the header.
- **Refresh rotates:** each `POST /refresh` deletes the used refresh token and returns a
  new pair. An unknown, used or expired refresh token gets `401`.
- **Logout** deletes the refresh token. The access token stays valid until it expires (at
  most 15 min).

### Keys

- One RSA 2048 key pair. The private key is in the Kubernetes Secret `auth-signing-key`,
  created once by `make auth-up` (like the Postgres passwords; CLAUDE.md rule 8).
- auth-service publishes the public key at `GET /.well-known/jwks.json` (standard JWKS
  format, with `kid`).
- **Other services verify tokens themselves:** a small `auth.py` per service (copied, not a
  shared package, same reason as `errors.py` in decision 017) fetches the JWKS once,
  caches it, and checks signature, `exp`, `iss` and `aud`. Only `RS256` is accepted, never
  the algorithm named in the token header. It gives endpoints a dependency such as
  `require_role(Role.TEACHER, Role.ADMIN)`. A wrong or expired token gets `401`; a valid
  token with the wrong role gets `403`.

### Users and passwords

- Tables in database `auth`:
  - `users`: `id`, `email` (unique, ignoring case), `password_hash`, `role`, `person_id`,
    `created_at`, `updated_at`;
  - `refresh_tokens`: `id`, `user_id`, `token_hash`, `expires_at`, `created_at`.
- `role` is the `Role` enum (`student`, `teacher`, `admin`), one role per user.
- `person_id` is the UUID of a student or teacher in people-service, or `null` (admins
  need not be a person). No foreign key across databases (rule 2); auth-service does not
  check that the id exists in the MVP.
- Passwords are hashed with **argon2id** (`argon2-cffi`, library defaults), at least 10
  characters. Hashes made with older parameters are rehashed at the next login.
- Login with an unknown email and login with a wrong password give the **same** `401`
  answer and take about the same time (a dummy hash is checked), so nobody can find out
  which e-mails have accounts.
- **First admin:** `make auth-up` creates the Secret `auth-admin` (e-mail and a random
  password). The migration hook Job creates that admin if no admin exists yet.
  `make passwords` prints the password.

### Routes

| Route                                             | Who             | What                                       |
| ------------------------------------------------- | --------------- | ------------------------------------------ |
| `POST /login`                                     | any             | e-mail + password → access + refresh token |
| `POST /refresh`                                   | any             | refresh token → new pair                   |
| `POST /logout`                                    | any             | deletes the refresh token                  |
| `GET /me`                                         | logged in       | id, e-mail, role, `person_id`              |
| `GET/POST /users`, `GET/PATCH/DELETE /users/{id}` | admin           | manage accounts and roles                  |
| `GET /.well-known/jwks.json`                      | services        | public key(s)                              |
| `GET /health`, `GET /metrics`                     | k8s, Prometheus | as every service                           |

### Placement

Stateless (the data is in PostgreSQL), so `carbon-aware: "true"` and moved by the
region-scheduler like people-service (decision 007). Migrations run in a Helm hook Job
(decision 018).

## Why

- **RS256 key pair, not HS256 with one shared secret.** With HS256 every service that can
  check a token can also create one, so a bug in any service could mint admin tokens. With
  RS256 only auth-service holds the private key; the others get the public key, which is
  not secret.
- **JWKS endpoint, not a public key copied into every chart.** It is the standard that
  PyJWT reads (`PyJWKClient`), the key can be rotated by adding a new `kid`, and no other
  chart needs to know about auth-service's keys.
- **Short JWT + stored refresh token, not a long-lived JWT.** A JWT cannot be cancelled
  before it expires. Keeping it short (15 min) and storing the refresh token makes logout
  and "delete this user" effective within 15 minutes, while services still verify without
  a call to auth-service (decision 012).
- **Opaque refresh token, not a JWT.** It is always looked up in the database anyway (to
  allow logout), so a signature adds nothing. It is stored only as a hash, so a leaked
  database copy does not contain usable tokens.
- **argon2id, not bcrypt or plain SHA-256.** OWASP's first recommendation for password
  storage; it is slow and memory-hard, which makes guessing expensive. bcrypt is the
  fallback if argon2 ever causes trouble; a fast hash (SHA-256) is never acceptable for
  passwords.
- **Own small service, not Keycloak.** Keycloak does all of this and more, but it is a
  large Java server (around 1 GB RAM) with its own database schema and admin UI to learn.
  We need three roles and five routes on a 16 GB laptop.
- **Not sessions in a server-side store.** A session would need every service to ask
  auth-service (or a shared Redis) on each request, which decision 012 rules out.

## Trade-offs

- A logged-out or deleted user's access token keeps working for up to 15 minutes, and a
  role change shows up only in the next token. Accepted for a university portal; a
  revocation list would remove the main benefit of JWTs.
- No rate limit on `POST /login` in the MVP: passwords can be guessed slowly. argon2id
  makes each guess expensive; a limit belongs in the gateway (roadmap 16).
- Inside the cluster tokens travel over plain HTTP until the gateway adds TLS at the edge
  (decision 012). The cluster ports listen on `127.0.0.1` only.
- If auth-service is down, nobody can log in or refresh, but tokens already issued keep
  working (services cached the public key). A service that starts while auth-service is
  down answers `503` to requests with a token until it can fetch the key.
- One role per user. A person who is both teacher and admin needs two accounts; a roles
  list can come later with a new decision.
- `person_id` is not checked against people-service, so a wrong id is possible. Revisit
  when the Admin UI creates users from a people-service list.
- Where the UI keeps tokens (memory, cookie) is decided with the UIs (roadmap 18–20).
