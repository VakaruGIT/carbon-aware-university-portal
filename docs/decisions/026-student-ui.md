# 026. Student UI: a copy of the Teacher UI, role settings in one file

- Status: Accepted; the pure-copy rule is changed by [035](035-student-pages.md) (a few per-UI paths,
  student pages that read people, curriculum, schedule and attendance); the refresh token stays on
  the device by [040](040-student-check-in-page.md)
- Date: 2026-11-03

## Context

Roadmap step 19, spec P4. The Student UI has the same three screens as the Teacher UI (decision
022): login, "logged in as …", logout, and refuses accounts of another role. Decision 022 says the
Student and Admin UIs "copy it". The gateway (decision 025) already routes the auth API on every
host in its `hosts` list and serves UI hosts over HTTPS only.

Copying the teacher-ui as it is would spread the role over about ten lines in five files
(`session.ts`, `Login.tsx`, `Me.tsx`, `index.html`, `messages.ts`). With three UIs, a fix in the
shared logic (refresh, retry, logout) would have to be made three times, and nothing would notice a
copy that was forgotten.

## Decision

**`services/student-ui/` is a copy of `services/teacher-ui/`; everything that differs between the
two UIs lives in one file, `src/portal.ts`.**

- **`src/portal.ts`** holds the role settings and nothing else:

  | Setting     | teacher-ui                     | student-ui                     |
  | ----------- | ------------------------------ | ------------------------------ |
  | role        | `teacher`                      | `student`                      |
  | title       | `Teacher portal`               | `Student portal`               |
  | denied text | `This portal is for teachers.` | `This portal is for students.` |
  | storage key | `teacher-ui.refresh_token`     | `student-ui.refresh_token`     |

  `session.ts`, `Login.tsx`, `Me.tsx` and the tests read these values instead of literals. The
  page `<title>` is set from `portal.ts` at start-up. The teacher-ui gets this change first, in the
  same step (no behaviour change), then it is copied.

- **Same files, checked by a test.** All files under `src/` and `tests/`, plus `nginx.conf`,
  `security-headers.conf`, `Dockerfile`, `vite.config.ts` and `tsconfig.json`, must be
  byte-identical between the UIs, except `src/portal.ts`. `package.json` and `package-lock.json`
  differ only in the package name and description: same scripts, dependencies and locked versions.
  A test in `deploy/tests/` compares them; a fix made in one UI and not the other fails CI.
- **Same stack and rules as decision 022:** Vite + React + TypeScript, Vitest, nginx-unprivileged,
  access token in memory, refresh token in `sessionStorage`, security headers, `/health` only, no
  `/metrics`. The Student UI calls only the auth API (`/api/auth/login`, `/refresh`, `/logout`,
  `/me`); student pages with classes come later ("Richer UIs").
- **Access:** `https://student.localhost:8443`. Its own chart `deploy/helm/student-ui/` (copy of
  the teacher-ui chart): HTTPS-only Ingress, carbon-aware, 2 replicas, no `affinity`.
  `student.localhost` is added to `hosts` in the gateway chart, so the `/api` routes and the
  HTTP redirect cover it (decision 025).
- **Chart tests:** `deploy/tests/test_teacher_ui.py` becomes `test_web_uis.py`, parametrized over
  the UI charts, so the Admin UI (step 20) adds one name to a list.
- **Deploy and CI:** `student-ui` joins `SERVICES` in the Makefile (after `teacher-ui`). CI needs
  no change: decision 023 already checks and builds every folder with a `package.json`.

## Why

- **Copy, not a shared npm package.** A shared package (npm workspace or a `web/shared` folder)
  removes the copy, but changes the build: each Dockerfile would need the parent folder as build
  context, and CI (decision 023) builds and tests each UI folder on its own. That is a tooling step
  of its own. The copy works with what exists today; the equality test removes its main risk.
- **One role file, not role literals spread around.** The diff between two UIs becomes one
  short file, easy to review and easy to explain. The Admin UI (step 20) is then "copy, change
  `portal.ts`".
- **Revisit after the Admin UI.** Three identical copies are the point where a shared package pays
  for its tooling; a new decision can extract it then, and the equality test shows exactly which
  files move.

## Trade-offs

- Three copies of the same code in the repo (about 400 lines of source and 400 of tests each). A fix
  is made once and copied; the test only says the copies differ, not which one is right.
- A dependency update must be made in every UI (`npm install` in each folder); the test fails CI
  if the locked versions differ.
- The teacher-ui is touched in this step (role values moved to `portal.ts`). Its behaviour and
  tests stay the same.
