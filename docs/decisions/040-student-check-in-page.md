# 040. Student check-in: the QR holds a link, student login kept across tabs, phone test mode

- Status: Accepted
- Date: 2026-11-07
- Changes [decision 039](039-teacher-attendance-page.md) (the QR value) and, for student-ui only,
  [decision 022](022-teacher-ui.md) (where the refresh token is kept).

## Context

Roadmap step 34. The teacher screen shows a code that changes every 10 s (decisions 038, 039).
A student must send it **while logged in** to student-ui: attendance-service takes the student
from the access token, never from the code. Three problems:

1. **Scanning.** An in-page camera scanner needs a library and a camera permission. Every phone
   camera app already reads QR codes, but only opens _links_.
2. **The login is per tab.** The refresh token is in `sessionStorage` (decision 022). A link
   opened by the camera app lands in a new tab, which is logged out, every time. Logging in takes
   longer than a code lives (about 20 s).
3. **Testing with a phone.** The k3d ports are bound to `127.0.0.1` (deploy/k3d/README.md), and
   `student.localhost` only resolves on the laptop. A phone cannot reach the portal.

## Decision

### 1. The QR holds a link

teacher-ui draws `https://<student host>/check-in?code=<code>` instead of the bare code. The
student host is the teacher page's own host with the leading `teacher.` replaced by `student.`,
same port: `teacher.localhost:8443` → `student.localhost:8443`, and in phone test mode
`teacher.192-168-1-23.sslip.io:9443` → `student.192-168-1-23.sslip.io:9443`. No setting is
needed. Under the QR, a small **Open check-in link** line shows the same link (for testing on one
laptop). attendance-service does not change.

### 2. The `/check-in` page in student-ui

A new tab **Check-in** (`/check-in`):

- with `?code=` and logged in: sends `POST /api/attendance/check-ins {code}` at once, removes the
  code from the URL, and shows the answer;
- not logged in: the login form, the code kept in the URL; after the login the same check-in runs
  (the page `/check-in?code=` is the one the app returns to);
- answers: `201` "You are checked in" with the time; `422 invalid_code` "The code changed. Scan
  the code on the screen again."; `409 session_closed` "This check-in is closed."; `403
not_on_roster` "You are not on the list of this class."; `409 already_checked_in` "You are
  already checked in."; `503` "Check-in not sent … scan the code again" (a retry would resend an expired code);
  a login that ended (`401`) "Your login has ended";
- without a code: "Scan the QR code on the teacher's screen with your phone camera", and the
  student's last check-ins (`GET /api/attendance/check-ins`, own rows only, decision 036).

No camera code and no scanner library: the phone's camera app scans, the link does the rest.

### 3. Student login kept across tabs

`portal.ts` gets `keepLogin: "tab" | "device"`. teacher-ui keeps `"tab"` (`sessionStorage`, as in
022); student-ui uses `"device"`: the refresh token goes to `localStorage`, so a link opened in a
new tab is already logged in. "Log out" removes it as before. The session code reads the flag;
everything else stays identical between the UIs (copy rule).

### 4. Phone test mode: `make phone`

For a real phone on the same Wi-Fi, without changing the cluster:

- `make phone` finds the laptop's LAN address (or takes `PHONE_IP=…`), upgrades the gateway,
  teacher-ui and student-ui charts with the extra hosts `teacher.<ip>.sslip.io` and
  `student.<ip>.sslip.io` (sslip.io is a public DNS name that answers with the IP written in it),
  and runs `kubectl port-forward --address 0.0.0.0 svc/traefik 9443:443` in the foreground.
- `Ctrl+C` stops it: the portal is then on `127.0.0.1` only again. `make phone-off` removes the
  extra hosts.
- The charts get a list value `extraHosts` (empty by default), so normal installs do not change.

### 5. How it is tested

| Level           | What                                                                                                                                                           |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| unit (Vitest)   | student-ui check-in page: each answer above, login then check-in, code removed from the URL, history list; teacher-ui QR value is the link; `keepLogin`        |
| copy test       | `deploy/tests/test_web_uis.py`: only `portal.ts`, `nav.ts` and the pages differ                                                                                |
| chart tests     | `extraHosts` empty by default; when set, Ingress and gateway routes carry them                                                                                 |
| laptop, browser | teacher in one window, student in a private window; **Open check-in link** → checked in; second time → already checked in; End check-in → closed               |
| phone           | `make phone`; teacher opens `https://teacher.<ip>.sslip.io:9443`; phone camera scans the QR → student login once → checked in; next scan → checked in directly |
| API, no browser | the curl script in student-ui's README: teacher opens a session, reads the code, student posts it                                                              |

The full steps are in [docs/testing-check-in.md](../testing-check-in.md).

## Why

- **A link in the QR, not an in-page scanner.** No library, no camera permission, works on every
  phone; the student also never has to find the portal first.
- **Derive the student host from the teacher host.** It works on `localhost` and in phone mode
  with no setting and no rebuild.
- **`localStorage` for the student only.** Without it, every scan arrives logged out and the code
  expires during the login. A script injected into the page could read `sessionStorage` just the
  same; what changes is that closing the tab no longer logs out (the refresh token lives 7 days,
  "Log out" ends it). Teachers keep the stricter per-tab login: their accounts can write.
- **Keep the 10 s code.** The rotating code is the security idea of L1; the first login may need
  one more scan, every later scan is instant.
- **Port-forward on demand, not a changed cluster.** The `127.0.0.1` binding stays the default; the
  portal is reachable from the Wi-Fi only while `make phone` runs, visibly in a terminal.
- **sslip.io, not editing the phone's hosts file.** A phone cannot edit its hosts file; sslip.io
  needs nothing installed.

## Trade-offs

- A student stays logged in on a shared computer until "Log out" or 7 days.
- The first scan of a student who is logged out may end with "scan again".
- Phone mode shows the Traefik self-signed certificate: the phone warns once per host.
- Phone mode needs internet for DNS (sslip.io) and a Wi-Fi that lets devices talk to each other
  (many university networks do not; a phone hotspot does). While it runs, anyone on that Wi-Fi
  can reach the portal's login page.
- The student host rule assumes the host names start with `teacher.` and `student.`.
