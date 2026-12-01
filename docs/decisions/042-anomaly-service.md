# 042. anomaly-service: Isolation Forest finds unusual attendance, an LLM writes the reason

- Status: Accepted; the service account of the header is the `auth-admin` login (section 4); a run stores the region the scan ran in, read from region-scheduler `GET /status`, by [047](047-codecarbon-for-the-ai-scan.md); the night window is replaced by green periods by [048](048-scan-in-green-windows.md)
- Date: 2026-11-21
- Adds the service account that [decision 024](024-shared-jwt-check.md) left for "a background job
  without a caller".

## Context

Use case UC10 and spec L4: a teacher should learn early which students drift away from a course,
without reading check-in lists by hand. It is the AI component of the project.

Forces:

- There are no labels ("this student dropped out"), so a model cannot learn from examples.
- A teacher must see **why** a student is flagged, in plain words, or the flag is useless.
- The scan is deferrable work: nobody waits for it at night, so it can wait for green electricity.
- Attendance data belongs to attendance-service (CLAUDE.md rule 2). The scan reads it through the
  API.
- The seed has no attendance history yet, so there is nothing to learn from.

## Decision

### 1. A new service, `anomaly-service`

Python, FastAPI, own database `anomaly` (decisions 002, 013, 018). Not critical. It is
`carbon-aware: "true"`, so the region-scheduler moves it like any stateless service. Its chart
sets no `affinity` (rule 6).

### 2. One scan per night, in the greenest hour

A plain loop (as in [decision 011](011-plain-scheduler-loop.md)) wakes every 10 minutes inside the
night window (default 22:00–06:00 UTC, configurable). It reads `GET /regions` from carbon-service
and runs the scan once per night:

- as soon as the best region's carbon intensity is at or below a threshold (default
  200 gCO2/kWh), or
- at the deadline (default 05:00 UTC), so a dirty night still gets a scan.

If carbon-service does not answer, the loop waits for the deadline. So the work shifts in time
(this decision) and in space (the region-scheduler).

### 3. Data: one bulk read from attendance-service

attendance-service gets one admin-only read: `GET /records?from=&to=` (paged as in decision 017).
It returns one row per roster entry: `session_id`, `course_id`, `teacher_id`, `opened_at`,
`student_id`, `present`, `minutes_late`, for finished sessions only (an open one would make
students who have not checked in yet look absent). The scan reads the 6 full weeks before this
week's Monday plus this week so far (configurable), the same weeks the seed writes. One read
replaces hundreds of per-session reads.

### 4. Login: the `auth-admin` account

anomaly-service logs in with the existing `auth-admin` Secret, as the seed Job does (decision 024).
It keeps the access token in memory and logs in again when the token expires. It uses only
`GET /records` and the carbon-service read.

### 5. The model: Isolation Forest

Features per (student, course), from the records:

| Feature         | Meaning                                                            |
| --------------- | ------------------------------------------------------------------ |
| `rate`          | share of sessions attended                                         |
| `rate_vs_class` | `rate` minus the course average                                    |
| `drop`          | rate in the 2 weeks up to the newest session minus the rate before |
| `streak`        | sessions missed in a row, up to now                                |
| `weekday_gap`   | absence rate on the worst weekday minus the student's other days   |
| `late`          | average minutes after the session opened                           |

Each scan trains a fresh scikit-learn `IsolationForest` on all rows (fixed `random_state`,
contamination 2%, configurable) and scores them. Isolation Forest also flags unusually **good**
attendance. So a row becomes a warning only when the model calls it an outlier **and** at least
one feature points the bad way: `rate_vs_class ≤ -0.15`, `drop ≤ -0.25`, `streak ≥ 2`,
`weekday_gap ≥ 0.4` or `late ≥ 7` minutes. Rows with fewer than 4 sessions are not scored, and a
scan with fewer than 20 rows flags nothing (no "normal" to compare with).

The 2% come from the seed data (step 38): with 1 800 rows it flags all 12 planted students and
6–7 other students whose attendance really is low (42–75%); 5% would add about 40 students with
ordinary noise. The rows go into the forest ordered by their figures, never by an id, so the same
attendance gives the same flags on every cluster.

### 6. The reason: a template, rewritten by an LLM

The strongest bad feature gives a template reason, e.g. "Missed the last 4 sessions; attendance
fell from 90% to 40% in two weeks". Then **Groq** (free tier, OpenAI-compatible
`chat/completions`, JSON mode, model in `GROQ_MODEL`) rewrites the templates into one short,
neutral sentence each. Flagged rows go in requests of 25, so a night with 30–40 warnings needs
two requests.

- **Only numbers go to Groq.** The prompt holds the features and the template, nothing else: no
  name, e-mail, student id, course name or teacher. Each row has a number that is valid only
  inside that request.
- **The LLM never decides who is flagged.** It only writes text. With no `GROQ_API_KEY`, a timeout
  (10 s), an error, a rate limit or an answer that does not parse, the template reason is kept.
  Each warning stores `reason_source`: `llm` or `template`.
- The API key is a Kubernetes Secret `groq-api`, filled from `.env` (`GROQ_API_KEY=`, empty in
  `.env.example`). It is never in the repo or in values files (rule 8).
- Calls use `httpx`, the HTTP client the services already have, not the Groq SDK.

### 7. Stored results and API

Tables: `runs` (id, started_at, finished_at, region, carbon, trigger `green` / `deadline` /
`manual`, rows_scored, flagged) and `warnings` (id, run_id, student_id, course_id, teacher_id,
score, features JSON, reason, reason_source, created_at). Teacher and course are copied from the
records, as in decision 038.

| Method | Path                            | Who                          | What it does                                         |
| ------ | ------------------------------- | ---------------------------- | ---------------------------------------------------- |
| `GET`  | `/warnings`                     | teacher (own courses), admin | warnings of the latest run; `?course_id=`            |
| `GET`  | `/runs`                         | admin                        | past scans: when, where, carbon, trigger, counts     |
| `POST` | `/runs`                         | admin                        | scan now, ignoring the green window (demo, `manual`) |
| `GET`  | `/health`, `/ready`, `/metrics` | —                            | liveness, database check, Prometheus                 |

Through the gateway: `/api/anomaly/warnings` and `/api/anomaly/runs` only (decision 025). Metrics:
scans by trigger, rows scored, warnings, LLM fallbacks, scan time, carbon at scan time.

### 8. Training and demo data: synthetic history

`make seed` adds 6 past weeks of sessions and check-ins. Most students attend 80–95%; a few get a
planted pattern (fade-out, always absent on one weekday, a long streak, always late). For that,
attendance-service gets an admin-only `POST /history` that takes past sessions with their
check-ins. It is off by default (`ALLOW_HISTORY_IMPORT=false`); `make seed` turns it on for the
seed only. Real check-ins use the QR path, never this route.

### 9. Steps

| Step | What                                                                                   |
| ---- | -------------------------------------------------------------------------------------- |
| 37   | this decision, anomaly-service README, spec L4, UC10                                   |
| 38   | attendance-service: `GET /records`, `POST /history`; `make seed` adds 6 weeks          |
| 39   | anomaly-service: loop, features, model, Groq reason with fallback, API, vital tests    |
| 40   | anomaly-service chart, Secret `groq-api`, database `anomaly`, gateway routes, diagrams |
| 41   | teacher-ui: Warnings tab                                                               |

## Why

- **Isolation Forest, not z-scores only.** A z-score looks at one feature at a time. The forest
  catches a combination (good overall rate, but a sharp drop and a weekday gap) and learns what
  is normal for this semester. It is still small, fast on a CPU and needs no labels.
- **Not supervised learning.** There are no labels, and planted seed labels would only teach the
  model our own rules.
- **The LLM explains, it does not judge.** Flags from an LLM change from run to run, cannot be
  tested, and would need more personal data in the prompt. The forest gives stable, testable
  flags; the LLM turns numbers into a sentence a teacher reads in two seconds.
- **Groq, not a local model.** A local LLM (for example Ollama) needs several GB of memory on the
  same laptop that runs the cluster. Groq has a free tier, and two or three requests per night are far
  below its limits. The API is OpenAI-compatible, so another provider is a change of base URL and model.
- **A loop, not a Kubernetes CronJob.** A CronJob starts at a fixed time. The loop can wait for the
  green hour and keeps the API up for teachers. It is the same pattern as the region-scheduler.
- **One bulk read, not RabbitMQ.** One consumer pulls once a night; a queue adds a broker for no
  gain. RabbitMQ (decision 010) stays for the first real event stream.
- **The admin account, not a new role.** A `service` role means a change in auth-service and in
  every service's role rules, for one job. The account is already a Secret in the cluster.

## Trade-offs

- anomaly-service holds the admin password while it runs, and admin may also write. Revisit with
  a read-only `service` role when a second background job needs a login.
- The 2% are tuned on the same planted data the demo shows, with no held-out data, and the
  features match the planted patterns closely (the seed's "last 2 weeks" is the `drop` window).
  Normal seed students attend at a steady 80–95%, cleaner than real ones. The demo shows that the
  pipeline works end to end, not how accurate it would be on real students.
- Feature numbers leave the cluster (to Groq, outside the EU). They carry no identifier, but they
  are still derived from personal data. Leaving `GROQ_API_KEY` empty turns the LLM off; the
  feature then still works with template reasons.
- The model is trained fresh each night; there is no saved model and no model versioning.
- With a few hundred rows, flags are noisy. Each warning is a hint for the teacher, not a verdict,
  and the UI says so.
- The demo flags come from planted patterns, so they show that the pipeline works, not that it is
  accurate on real students.
- Groq's free-tier limits and models change. `GROQ_MODEL` is a setting, and the fallback keeps the
  feature working without Groq.
