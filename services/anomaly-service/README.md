# anomaly-service

Roadmap steps 37–41 (37: docs). Decision: [042 — anomaly-service](../../docs/decisions/042-anomaly-service.md).
Also [024 — shared JWT check](../../docs/decisions/024-shared-jwt-check.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[011 — plain loop](../../docs/decisions/011-plain-scheduler-loop.md).
Spec: L4 in [spec.md](../../docs/spec.md). Use case: UC10 in [use-cases.md](../../docs/use-cases.md).

**The AI component.** Once a night, when electricity is green, it reads attendance from
attendance-service, finds students whose attendance looks unusual (Isolation Forest), and stores a
warning with a short reason for the teacher. An LLM (Groq) writes the reason from numbers only; if
it is not available, a template reason is used.

Status: planned. Nothing below is built yet.

## API

Decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors, `limit` /
`offset` lists. Through the gateway: `/api/anomaly/<path>` (`/warnings` and `/runs` only).

| Method | Path                            | Who                          | What it does                                     |
| ------ | ------------------------------- | ---------------------------- | ------------------------------------------------ |
| `GET`  | `/warnings`                     | teacher (own courses), admin | warnings of the latest run; `?course_id=`        |
| `GET`  | `/runs`                         | admin                        | past scans: when, where, carbon, trigger, counts |
| `POST` | `/runs`                         | admin                        | scan now, ignoring the green window (demo)       |
| `GET`  | `/health`, `/ready`, `/metrics` | —                            | liveness, database check, Prometheus             |

A warning:

```json
{
  "id": "…",
  "student_id": "…",
  "course_id": "…",
  "score": -0.21,
  "features": {
    "rate": 0.5,
    "rate_vs_class": -0.38,
    "drop": -0.5,
    "streak": 4,
    "weekday_gap": 0.1,
    "late": 2.0
  },
  "reason": "Missed the last four sessions after attending almost all of them before.",
  "reason_source": "llm",
  "created_at": "2026-11-22T03:10:00Z"
}
```

## How a scan works

1. **When.** Every 10 min inside the night window: if the best region is green enough, or the
   deadline is reached, and there was no scan tonight, scan.
2. **Read.** Log in with the `auth-admin` account, `GET /records` from attendance-service for the
   last 6 weeks.
3. **Features** per (student, course): `rate`, `rate_vs_class`, `drop`, `streak`, `weekday_gap`,
   `late` (meaning in decision 042). Fewer than 4 sessions: not scored.
4. **Model.** Fresh `IsolationForest` on all rows; a row is a warning only if it is an outlier and
   a feature points the bad way.
5. **Reason.** Template from the strongest bad feature; one Groq request rewrites all templates.
   Only numbers are sent, no ids or names.
6. **Store** the run and its warnings.

## Data

Database `anomaly` in the shared PostgreSQL (decision 013), migrations with Alembic (hook Job).

| Table      | Columns                                                                                                                                                       |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runs`     | `id`, `started_at`, `finished_at`, `region`, `carbon`, `trigger` (`green` / `deadline` / `manual`), `rows_scored`, `flagged`                                  |
| `warnings` | `id`, `run_id` FK → `runs`, `student_id`, `course_id`, `teacher_id`, `score`, `features` (JSON), `reason`, `reason_source` (`llm` / `template`), `created_at` |

## Configuration (environment variables)

| Variable                                 | Default                          | Meaning                                    |
| ---------------------------------------- | -------------------------------- | ------------------------------------------ |
| `DATABASE_URL`                           | —                                | from Secret `postgres-anomaly`             |
| `AUTH_SERVICE_URL`                       | `http://auth-service:8000`       | login and public key                       |
| `AUTH_ADMIN_EMAIL` / `…PASSWORD`         | —                                | from Secret `auth-admin`                   |
| `ATTENDANCE_SERVICE_URL`                 | `http://attendance-service:8000` | `GET /records`                             |
| `CARBON_SERVICE_URL`                     | `http://carbon-service:8000`     | `GET /regions`                             |
| `NIGHT_START` / `NIGHT_END` / `DEADLINE` | `22:00` / `06:00` / `05:00`      | night window and latest scan time (UTC)    |
| `GREEN_THRESHOLD`                        | `200`                            | gCO2/kWh at or below which the scan starts |
| `HISTORY_WEEKS`                          | `6`                              | how far back the scan reads                |
| `CONTAMINATION`                          | `0.05`                           | expected share of outliers                 |
| `GROQ_API_KEY`                           | empty (LLM off)                  | from Secret `groq-api`                     |
| `GROQ_MODEL`                             | set in the chart                 | Groq model id                              |
| `GROQ_TIMEOUT`                           | `10`                             | seconds                                    |

## Why

- **Why an LLM at all, if the forest decides?** Six numbers mean little to a teacher; one sentence
  does. The LLM only writes; it never adds or removes a warning.
- **Why only numbers to Groq?** Attendance is personal data. Without ids or names the text cannot
  be linked to a student outside the cluster.
- **Why wait for green and not run at a fixed time?** Nobody waits for the result at night, so the
  scan can run in the cleanest hour. The deadline makes sure it still runs every night.

Full reasons and alternatives: decision 042.

## Tests (planned, vital paths only)

| Area         | Test                                                                                       |
| ------------ | ------------------------------------------------------------------------------------------ |
| features     | rate, drop, streak, weekday gap, late from known records; fewer than 4 sessions skipped    |
| model        | a planted fade-out is flagged; perfect attendance is never a warning                       |
| when to scan | green → scan; dirty → wait; deadline → scan; carbon-service down → deadline; one per night |
| reason       | no key, timeout, `429`, bad JSON → template reason, `reason_source: template`              |
| privacy      | the Groq request holds no student id, course id, name or e-mail                            |
| access       | teacher sees only own courses; student `403`; `POST /runs` admin only                      |

No test needs internet or a cluster: Groq, auth-service, attendance-service and carbon-service are
mocked.

## Trade-offs

See decision 042: admin login, feature numbers leave the cluster, fresh model each night, noisy
flags on small data, planted demo data.
