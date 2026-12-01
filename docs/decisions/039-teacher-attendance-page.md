# 039. Teacher attendance page: QR shown with `qrcode.react`, writes through the session

- Status: Accepted; the QR value is changed by [040](040-student-check-in-page.md), names added by [041](041-check-in-names-and-teacher-scope.md)
- Date: 2026-11-07

## Context

Roadmap step 33. attendance-service (decision 038) gives the teacher a code string that changes
every 10 s; the teacher UI must show it as a QR image the students can scan from the room. Today
teacher-ui has one page ("logged in as") and the shared session (`src/auth/session.ts`) offers
only `getJson`: no UI page writes yet. Decision 035 lets each UI have its own pages
(`src/pages/`, `src/nav.ts`); everything else, including `package.json`, stays identical between
the role UIs (copy test).

## Decision

### The page

A new tab **Attendance** (`/attendance`) in teacher-ui, after Home:

1. **My classes.** The teacher's weekly classes with subject, weekday, time and room. One button
   per class: **Start check-in**, or **Show QR** when the class already has an open session.
   Reads (all through the gateway, as the teacher):
   - `GET /api/schedule/classes?teacher_id=<me>&limit=200`
   - `GET /api/curriculum/courses?teacher_id=<me>&limit=200`, then `GET /api/curriculum/subjects/{id}`
     for each of its subjects (a teacher has 1–3 courses)
   - `GET /api/schedule/rooms?limit=200`
   - `GET /api/attendance/sessions?open=true`
2. **Check-in screen** (`/attendance?session=<id>`, so a reload keeps it). A large QR of the
   current code, "changes in N s", "present: 27 of 30", and **End check-in**.
   - `GET /api/attendance/sessions/{id}/code` again when `expires_in` runs out;
   - `GET /api/attendance/sessions/{id}` every 5 s for the counts;
   - `POST /api/attendance/sessions/{id}/close`; afterwards the screen shows the final count.
   - When the session closes by itself (15 min), the code call answers `409 session_closed` and
     the screen shows the final count.
3. Errors: `409 session_already_open` opens the existing session's screen; `503` shows the
   alert with "Try again" (as on the student pages); `403` (not the class's teacher) shows an
   alert.

### Shared changes (both UIs, copy rule)

- `session.ts` gets `postJson(path, body)`: same token handling as `getJson` (refresh once on
  `401`, then log out), JSON body, problem+json errors with their `type`. `PageProps.session`
  offers it next to `getJson`.
- `package.json` of both UIs gets **`qrcode.react` 4.2.0** (pinned). student-ui does not use it
  yet; the copies stay identical.

### Tests (Vitest, mocked fetch)

List with "Start check-in" and "Show QR"; start → `POST` and the QR screen; the code is fetched
again after `expires_in`; counts refresh; End check-in → `POST …/close` and the final count;
`session_closed` from the code call → final count; `session_already_open` → the open session;
`503` → alert with Try again; the URL keeps `?session=`; `postJson` refreshes once on `401`.

## Why

- **`qrcode.react`, not `qrcode` or own code.** It renders an `<svg>` with React elements: no
  `data:` image URL (the CSP allows only `'self'`), no `innerHTML`. ISC licence, no
  dependencies, peer React 19. `qrcode` (node-qrcode) returns an SVG string or a data URL,
  which needs `dangerouslySetInnerHTML` or a CSP change. A QR encoder by hand is error-correction
  maths we should not own.
- **Poll the code, not compute it in the browser.** The HMAC key never leaves the service
  (decision 038); one small `GET` every 10 s per open screen is cheap.
- **Poll the counts every 5 s, no WebSocket or server-sent events.** One teacher screen per
  class; a new protocol and gateway setting for a counter is not worth it.
- **Session id in the URL.** A teacher who reloads, or opens the page on the projector's PC,
  gets the same screen.
- **`postJson` in the shared session, not a fetch in the page.** Token refresh and the error
  shape stay in one place; the student check-in (step 34) uses the same call.

## Trade-offs

- The screen shows counts, not names: people-service has no multi-id filter for students
  (decision 035 added it for teachers only). Names of present students are a later step.
- student-ui carries an unused dependency until step 34 (about 15 KB, not in its bundle while
  unused: Vite tree-shakes it).
- A teacher screen polls about 18 times a minute while open (code + counts).
- The QR is as readable as the projector: size is the full content width, error correction
  level `M`.
