# anomaly-service

Roadmap steps 37 (docs), 38 (history, in attendance-service), 39 (service), 40 (chart), 41
(teacher UI), 44 (AI row in Grafana), 47 (CodeCarbon), 48 (green windows). Decisions: [042 — anomaly-service](../../docs/decisions/042-anomaly-service.md),
[047 — CodeCarbon](../../docs/decisions/047-codecarbon-for-the-ai-scan.md),
[048 — green windows](../../docs/decisions/048-scan-in-green-windows.md).
Also [024 — shared JWT check](../../docs/decisions/024-shared-jwt-check.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[011 — plain loop](../../docs/decisions/011-plain-scheduler-loop.md).
Spec: L4 in [spec.md](../../docs/spec.md). Use case: UC10 in [use-cases.md](../../docs/use-cases.md).

**The AI component.** Whenever electricity is green (at most once per 6 hours, at least once a
day), it reads attendance from
attendance-service, finds students whose attendance looks unusual (Isolation Forest), and stores a
warning with a short reason for the teacher. An LLM (Groq) writes the reason from numbers only; if
it is not available, a template reason is used. CodeCarbon measures the energy of each scan.

Status: done: docs (step 37), history (step 38), service (step 39), chart (step 40), teacher-ui
Warnings tab (step 41), Grafana row (step 44), CodeCarbon (step 47), green windows (step 48).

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
  "teacher_id": "…",
  "run_id": "…",
  "score": -0.031,
  "features": {
    "sessions": 12,
    "rate": 0.58,
    "class_rate": 0.87,
    "rate_vs_class": -0.29,
    "recent_rate": 0.0,
    "before_rate": 0.88,
    "drop": -0.88,
    "streak": 4,
    "worst_weekday": "monday",
    "weekday_gap": 0.17,
    "late": 2.2
  },
  "reason": "Missed the last four sessions after attending almost all of them before.",
  "reason_source": "llm",
  "created_at": "2026-11-22T03:10:00Z"
}
```

## How a scan works

1. **When** (`app/window.py`, decision 048). Every 10 min the loop looks. The day has four periods
   of 6 h (00, 06, 12, 18 UTC). A period without an automatic scan asks carbon-service for the best
   region: at or below 200 gCO2/kWh it scans (`green`), day or night. 24 h without an automatic
   scan: it scans anyway (`deadline`). carbon-service down = not green, so it waits for the
   deadline. A service that has never scanned scans at once. A PostgreSQL advisory lock keeps one
   scan at a time, also with several replicas.
2. **Read** (`app/clients.py`). Log in with the `auth-admin` account, `GET /records` from
   attendance-service for the 6 full weeks before this week's Monday plus this week so far (the
   weeks the seed writes), page by page; finished sessions only. A `401` logs in again once.
3. **Features** (`app/features.py`) per (student, course): `rate`, `rate_vs_class`, `drop`,
   `streak`, `weekday_gap`, `late`. "Recent" for `drop` is the 2 weeks up to the newest session in
   the data, so a week without classes is not a drop. Fewer than 4 sessions: not scored.
4. **Model** (`app/model.py`). A fresh `IsolationForest` (200 trees, `random_state` 42,
   contamination 2%) on all rows. A row is a warning only if it is an outlier **and** points the
   bad way: `rate_vs_class ≤ -0.15`, `drop ≤ -0.25`, `streak ≥ 2`, `weekday_gap ≥ 0.4` or
   `late ≥ 7` min. Fewer than 20 rows: nothing is flagged.
5. **Reason** (`app/reasons.py`). A template from the one or two strongest signals ("Missed the
   last 4 sessions; attendance fell from 88% to 0% in the last two weeks."). With `GROQ_API_KEY`
   set, Groq rewrites them, 25 per request, JSON mode, temperature 0.2. The request holds a number
   per row, the figures above and the draft: no id, name, e-mail or course. Any failure (no key,
   timeout, `429`, not JSON, wrong shape, a text over 300 characters) keeps the template.
   Groq's free tier limits tokens per minute: a `429` is retried once, after the wait Groq
   names (2 s when it names none; no retry above 60 s). Model: `openai/gpt-oss-120b` (smaller models refuse a batch of 25 on the
   free tier's output limit). It is a reasoning model: with `reasoning_effort: low` it thinks in a
   few dozen tokens, so the 25 reasons fit its output; with the default effort the thinking used
   most of the output and the JSON came back cut off.
6. **Measure** (`app/energy.py`, decision 047). Steps 2–5 run inside CodeCarbon's
   `OfflineEmissionsTracker` (process mode, no files, no network). The region the scan runs in
   comes from region-scheduler `GET /status`; its live intensity from carbon-service is forced
   into the tracker, so the grams use our grid data. Scheduler down: the best region is used. A
   CodeCarbon failure leaves energy and CO2 empty; the scan goes on.
7. **Store** the run and its warnings in one transaction. Nothing is stored when the read fails;
   the next round tries again.

`POST /runs` runs steps 2–7 now (trigger `manual`), whatever the clock; it counts for neither
rule of step 1.

## Data

Database `anomaly` in the shared PostgreSQL (decision 013), migrations with Alembic (hook Job).

| Table      | Columns                                                                                                                                                                |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runs`     | `id`, `started_at`, `finished_at`, `region`, `carbon`, `trigger` (`green` / `deadline` / `manual`), `rows_scored`, `flagged`, `energy_kwh`, `emissions_g` (CodeCarbon) |
| `warnings` | `id`, `run_id` FK → `runs`, `student_id`, `course_id`, `teacher_id`, `score`, `features` (JSON), `reason`, `reason_source` (`llm` / `template`), `created_at`          |

## Configuration (environment variables)

| Variable                   | Default                          | Meaning                                      |
| -------------------------- | -------------------------------- | -------------------------------------------- |
| `DATABASE_URL`             | —                                | from Secret `postgres-anomaly`               |
| `AUTH_SERVICE_URL`         | `http://auth-service:8000`       | login and public key                         |
| `AUTH_ADMIN_EMAIL`         | —                                | from Secret `auth-admin`                     |
| `AUTH_ADMIN_PASSWORD_FILE` | —                                | the mounted Secret, read at every login      |
| `AUTH_ADMIN_PASSWORD`      | —                                | used when there is no file (local runs)      |
| `ATTENDANCE_SERVICE_URL`   | `http://attendance-service:8000` | `GET /records`                               |
| `CARBON_SERVICE_URL`       | `http://carbon-service:8000`     | `GET /regions`                               |
| `REGION_SCHEDULER_URL`     | `http://region-scheduler:8000`   | `GET /status`: where the scan runs (047)     |
| `DEPLOYMENT_NAME`          | `anomaly-service`                | this Deployment's name in `/status`          |
| `SCAN_EVERY_HOURS`         | `6`                              | period with at most one automatic scan       |
| `MAX_HOURS_WITHOUT_SCAN`   | `24`                             | then it scans even on a dirty grid           |
| `GREEN_THRESHOLD`          | `200`                            | gCO2/kWh at or below which the scan starts   |
| `HISTORY_WEEKS`            | `6`                              | how far back the scan reads                  |
| `CONTAMINATION`            | `0.02`                           | expected share of outliers                   |
| `LOOP_SECONDS`             | `600`                            | how often the loop looks                     |
| `SERVICE_TIMEOUT`          | `10`                             | seconds per call to another service          |
| `AUTH_TIMEOUT`             | `2`                              | seconds for the public key of auth-service   |
| `LOOP`                     | `on`                             | `off`: no scan loop (tests)                  |
| `GROQ_BASE_URL`            | `https://api.groq.com/openai/v1` | OpenAI-compatible API                        |
| `GROQ_API_KEY`             | empty (LLM off)                  | from Secret `groq-api`                       |
| `GROQ_MODEL`               | `openai/gpt-oss-120b`            | Groq model id (check the Groq console)       |
| `GROQ_TIMEOUT`             | `10`                             | seconds                                      |
| `GROQ_REASONING_EFFORT`    | `low`                            | thinking before the answer; empty = not sent |

## Metrics

| Metric                                | Labels                      | Meaning                                       |
| ------------------------------------- | --------------------------- | --------------------------------------------- |
| `anomaly_scans_total`                 | `trigger`                   | scans finished: `green`, `deadline`, `manual` |
| `anomaly_scan_failures_total`         | —                           | scans or loop rounds that stopped on an error |
| `anomaly_rows_scored`                 | —                           | student-course rows of the last scan          |
| `anomaly_warnings`                    | —                           | warnings of the last scan                     |
| `anomaly_reason_fallbacks_total`      | —                           | warnings that kept the template reason        |
| `anomaly_reasons_total`               | `source`                    | reasons stored, by `llm` or `template`        |
| `anomaly_scan_seconds`                | —                           | duration of the last scan                     |
| `anomaly_scan_carbon_gco2_kwh`        | —                           | carbon of the scan's region at the last scan  |
| `anomaly_scan_energy_kwh`             | —                           | energy of the last scan (CodeCarbon)          |
| `anomaly_scan_emissions_grams`        | —                           | CO2 of the last scan                          |
| `anomaly_last_scan_timestamp_seconds` | —                           | when the last scan finished                   |
| `anomaly_requests_total`              | `method`, `route`, `status` | requests served                               |
| `anomaly_up`                          | —                           | 1 when the last database check worked         |

## Kubernetes (chart `deploy/helm/anomaly-service/`, step 40)

One carbon-aware Deployment (1 replica, no `affinity`: the region-scheduler places it), the
migration hook Job on the platform node, a Service and a ServiceMonitor. Secrets:

- `postgres-anomaly`: its database (`make postgres-up`).
- `auth-admin`: the e-mail as an environment variable, the password as a mounted file
  (`AUTH_ADMIN_PASSWORD_FILE`), so a new one from `make seed SEED_PASSWORD=...` is used at the
  next login without a restart.
- `groq-api` (optional): `make anomaly-secrets` (part of `make up`) creates it from `GROQ_API_KEY`
  in `.env`, through a private temporary file that is removed again. When the key changed, a running
  anomaly-service is restarted to read it. No key in `.env`: no Secret is created, template
  reasons; an old Secret stays until `kubectl delete secret groq-api`.

Gateway: `/api/anomaly/warnings` and `/api/anomaly/runs` only (decision 025).

```sh
make postgres-up        # once on an existing cluster: database anomaly and its Secret
make up                 # or: make anomaly-secrets && make deploy SERVICE=anomaly-service
make seed               # 6 past weeks of attendance with planted patterns (step 38)
```

Demo without waiting for green power: `POST /api/anomaly/runs` as admin (Swagger: port-forward
`svc/anomaly-service 8042:8000`, then `http://localhost:8042/docs`), then `GET /warnings`.

## Why

- **Why an LLM at all, if the forest decides?** Six numbers mean little to a teacher; one sentence
  does. The LLM only writes; it never adds or removes a warning.
- **Why only numbers to Groq?** Attendance is personal data. Without ids or names the text cannot
  be linked to a student outside the cluster.
- **Why wait for green and not run at a fixed time?** Nobody waits for the result, so the scan can
  run when power is cleanest, and that is not always at night: solar makes midday clean in the
  south. Periods of 6 h scan up to four times on a clean day; the 24 h deadline makes sure it
  still runs on a dirty one (decision 048).

- **Why contamination 2%?** Tuned on the seed (1 800 rows): all 12 planted students and 6–7 others
  with really low attendance (42–75%). 5% added about 40 students with ordinary noise.
  `tests/test_seed_data.py` checks it on the seed's own plan. It is tuned on the demo data
  itself, so it shows the pipeline works, not real accuracy (decision 042, trade-offs).
- **Why are rows ordered by their figures before the forest?** The forest's random sample
  depends on the row order. Ordered by ids, another cluster (other UUIDs) would flag other
  students.
- **Why "recent" from the newest session and not from now?** The seed's last week is a past week;
  a scan a few days later would otherwise see "no sessions lately" for everyone.
- **Why a password file and not an environment variable?** `make seed SEED_PASSWORD=...` changes
  the admin password and the Secret. A mounted Secret file follows; an environment variable
  would keep the old password until the pod restarts.

Full reasons and alternatives: decision 042.

## Tests

`uv run pytest` in this folder (needs Docker: a throwaway PostgreSQL, as in the other services).
97 tests.

| Area         | Test                                                                                                                                                                           |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| features     | rate, class rate, drop, streak, weekday gap, late from known records; fewer than 4 sessions skipped; no id in figures                                                          |
| model        | planted fade-out, weekday, streak, late are flagged; perfect attendance never, at any contamination; same rows → same flags; too few rows → none                               |
| when to scan | four periods a day; green → scan, also by day; one per period; dirty → wait up to 24 h; carbon-service down → deadline; never scanned → scan now                               |
| reason       | templates; no key → no call; LLM text used; down, `429`, not JSON, wrong shape, too long, `n` not an int or out of range → template; partial answer; batches of 25             |
| privacy      | the Groq request holds no UUID, no e-mail                                                                                                                                      |
| API          | manual scan stores warnings; teacher sees own courses only; roles `403`; no token `401`; latest run only; attendance down → `503`, nothing stored; scan running → `409`        |
| loop         | green once per period, next period again; dirty grid → 24 h deadline; a manual scan does not use up the period; retry after a failed read; expired admin token → one new login |
| seed data    | on the seed's 720 planted sessions at the default 2%: all 12 planted students, at most 8 others; same flags with other ids; window from Monday                                 |
| lock         | a held lock → busy, `409`, nothing stored; a period's scan another replica just did is skipped; a failed unlock drops the connection                                           |
| login        | the token checks of decision 024 (copied `auth.py`): bad, expired, wrong audience / issuer / role / kid, HS256 and `none` refused, auth-service away                           |
| migrations   | upgrade / downgrade; models match the migration                                                                                                                                |

No test needs internet or a cluster: Groq, auth-service, attendance-service and carbon-service are
mocked.

## Trade-offs

See decision 042: admin login, feature numbers leave the cluster, fresh model each scan, noisy
flags on small data, planted demo data. Also: the image is about 680 MB (scikit-learn and SciPy),
against about 330 MB for attendance-service.

- **Green is checked on the best region, the CO2 is counted where the scan runs.** The
  region-scheduler moves anomaly-service in the first wave (class `flexible`, decision 045), so a
  scan right after the grid turns green may still run in the old region for a minute or two. The
  stored carbon and CO2 show where it really ran.
- **CodeCarbon measures this pod only.** The time spent waiting for Groq is counted, the energy
  of Groq's own servers is not.
