# 054. Optional trusted local certificates with mkcert

- Status: Accepted; replaces the certificate part of [025](025-gateway.md)
- Date: 2026-12-01

## Context

Decision 025 uses Traefik's built-in self-signed certificate, so the browser warns once per UI host.
It left a trusted local certificate (mkcert) to a later decision. The portal must still start on
Linux, macOS and Windows for someone who does not have mkcert.

## Decision

**mkcert is optional. `make up` uses it when it is ready, and otherwise prints a hint and continues.**

- **`make up`**, before the gateway step:

  | State                                       | What `make up` does                                  |
  | ------------------------------------------- | ---------------------------------------------------- |
  | Secret `portal-tls` exists                  | nothing                                              |
  | Secret missing, mkcert and its CA exist     | creates the certificate and upgrades the gateway     |
  | Secret missing, mkcert installed, no CA yet | prints "run `make certs`" and continues              |
  | Secret missing, mkcert not installed        | prints the install command per OS, then `make certs` |
  | Creating the certificate fails              | prints the error and continues                       |

  It never waits for input and never fails because of certificates.

- **`make certs`** (new, in `make help`) runs `mkcert -install`, creates the certificate if it is
  missing and upgrades the gateway. Here a missing mkcert or a failure is an error.
  `make certs FORCE=1` replaces an existing certificate.
- **Names:** `teacher.localhost`, `student.localhost`, `admin.localhost`, the gateway's `hosts`. A
  test checks that both lists match.
- **Storage:** Kubernetes TLS Secret `portal-tls` in the `carbon-portal` namespace. The temporary
  `*.pem` files (ignored by git) are deleted after the Secret is created, also on failure. The CA
  key stays in mkcert's own folder and never enters the cluster or the repo.
- **Traefik:** the gateway chart adds a `TLSStore` named `default` that uses `portal-tls`, only when
  the Secret exists (Helm `lookup`). Without it Traefik keeps its self-signed certificate. The UI
  charts do not change.
- **CD** does not create certificates. Its `make gateway-up` keeps an existing one, because `lookup`
  finds the Secret.

## Why

- **A hint, not a pause.** A prompt would block scripts and stop people who do not mind the warning.
- **`mkcert -install` only in `make certs`.** It changes the computer's trust store, and asks for
  confirmation on Windows or a password on Linux and macOS. That needs a clear choice by the user
  and would stop `make up`.
- **mkcert, not our own openssl CA.** openssl can create the files, but we would have to write the
  trust step for each OS.
- **Not cert-manager.** One more chart and CRDs, and the CA must still be trusted on each computer.
- **Not Let's Encrypt.** It cannot issue certificates for `.localhost`.
- **`lookup`, not a Helm value.** A value would be lost on every `make gateway-up`, also in CD.

## Trade-offs

- Whoever holds mkcert's `rootCA-key.pem` can impersonate any site to this computer. Never share it;
  each person has their own CA.
- The phone (`make phone`) still warns: its `sslip.io` names change with the Wi-Fi address and the
  phone does not trust the CA.
- Firefox and Snap/Flatpak browsers can keep their own trust store and still warn.
- `make down` deletes the Secret; the next `make up` creates it again.
- No automatic renewal: before expiry, run `make certs FORCE=1`.
- `helm template` has no cluster, so `lookup` finds nothing there: chart tests cover only the case
  without a certificate. The other case needs a live check on each OS.
- Traefik allows one `TLSStore` named `default` in the whole cluster; no other chart may add one.
