# CLAUDE.md — project rules

RMO University Portal: a carbon-aware university portal (RMO University is fictional). Course
project (AI Cloud Computing). UI look: [docs/design-system.md](docs/design-system.md).
Kubernetes platform that moves workloads between 3 abstract regions based on live
grid carbon intensity and electricity price. Business microservices run on top (people,
curricula, timetable, QR attendance, AI anomaly detection); sensor alarms and timetable
generation come later.

**These rules are binding. Follow them strictly. If a request conflicts with a rule,
say so and ask before breaking it.**

## Rule 0 — Sequence principle: big goal, small steps

The big goal is in [docs/roadmap.md](docs/roadmap.md). We reach it one small step
at a time.

1. **One step at a time per person.** Andrei and Dima work in parallel; each works
   only on their own current step from the roadmap (owners in [TODO.md](TODO.md)). A
   step is small: one service, one chart, one workflow, one document — never several
   at once.
2. **Docs first, then code.** A step starts with its documentation (decision file,
   spec/use-case update, service README). Code starts only after the user approves
   that documentation.
3. **Ask before the next step.** When a step is done, stop, summarise what changed,
   and wait for the user to approve the next step.
4. **Never do this:**
   - never write code the user has not explicitly asked for in the current step;
   - never jump ahead to later steps "because it is faster";
   - never create many files across several services in one go;
   - never mark a step done without its docs and vital tests.

## Where things are

- Roadmap (big goal, steps, current step): [docs/roadmap.md](docs/roadmap.md)
- Future work (not built yet): [docs/future-work.md](docs/future-work.md)
- Tasks per person (Andrei, Dima): [TODO.md](TODO.md) — tick items when done
- Spec (features, non-functional requirements): [docs/spec.md](docs/spec.md)
- Use cases: [docs/use-cases.md](docs/use-cases.md)
- Architecture decisions: [docs/decisions/](docs/decisions/README.md)
- Diagrams (PlantUML): [docs/diagrams/](docs/diagrams/)
- Services: `services/<name>/` (each has its own README)
- Kubernetes: `deploy/k3d/` (cluster), `deploy/helm/<service>/` (charts), `deploy/monitoring/`
- CI/CD: `.github/workflows/`
- Common commands: `Makefile`

## Architecture rules

1. **Decision before code.** Any architecture-level choice (new service, new tool,
   new data store, new protocol, changed scaling rule) gets a file in
   `docs/decisions/NNN-title.md` _before_ the code. Use the template in
   `docs/decisions/README.md`. Never rewrite an accepted decision — supersede it
   with a new one.
2. **Each service owns its data.** No shared database schema, no reading another
   service's tables. Talk through HTTP APIs or RabbitMQ.
3. **Every service exposes** `GET /health` and `GET /metrics` (Prometheus format).
   Exception: web UIs (static nginx) expose `/health` only ([decision 022](docs/decisions/022-teacher-ui.md)).
   Every Python service sends OpenTelemetry traces to Tempo through the shared `app/tracing.py`
   ([decision 049](docs/decisions/049-opentelemetry-tracing-tempo.md)).
4. **Critical services are never scaled down for carbon.** Critical = attendance, alarm (when they
   exist). They may move, but only with a rolling update that keeps replicas ready all the time
   ([decision 055](docs/decisions/055-attendance-moves-without-anchor.md)).
5. **Stateful components (databases, RabbitMQ) stay on the platform node** (their home,
   decisions 007 and 013). Only stateless services are moved by the region-scheduler.
6. **The region-scheduler owns `nodeAffinity`** of Deployments labeled
   `carbon-aware: "true"`. Helm charts of those services must NOT set `affinity`.
7. **Regions are abstract**: `west` (FR), `central` (DE), `south` (ES). Never
   hardcode a country in service logic — use the region config.
8. **No secrets in the repo.** Use `.env.example` with placeholders and Kubernetes
   Secrets. Never commit tokens, kubeconfigs or passwords.
9. **Energy-Charts attribution** must stay visible in docs and the Grafana
   dashboard: "Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0".

## Stack rules

- Python 3.12, FastAPI, managed with **uv** (`pyproject.toml` + `uv.lock` per service).
  JS/React allowed for small UIs.
- Lint/format: **ruff**. Tests: **pytest**.
- One Dockerfile per service, non-root user, `python:3.12-slim` base (web UIs: Node build,
  unprivileged nginx runtime, decision 022).
- Kubernetes locally with **k3d**; everything deployed with **Helm** (own charts
  and third-party ones).
- Messaging: **RabbitMQ** (not Kafka) when needed.
- Images go to GHCR: `ghcr.io/dumitrulunic/<service>`.
- **Everything must work on Linux, macOS and Windows.** The team uses different systems
  (Windows means Docker Desktop + Git Bash). So: Makefile recipes and scripts use only
  portable shell (no GNU-only flags, and no Unix-only paths such as `/dev/stdin` handed to
  native programs like `kubectl` or `docker`); Python uses `pathlib` and no Unix-only calls
  (`os.getuid` …); tests need no tool that exists on one system only. If a step is checked
  on one system only, its README says which and what is still untested.

## Formatting rules

Set in [.editorconfig](.editorconfig), [.prettierrc.json](.prettierrc.json) and each
service's `pyproject.toml` (ruff). Editors and formatters must follow them.

| Files                                  | Indent   | Line length                    | Formatter   |
| -------------------------------------- | -------- | ------------------------------ | ----------- |
| Python                                 | 4 spaces | 100                            | ruff format |
| YAML, JSON, Markdown, JS/TS, CSS, HTML | 2 spaces | 100 (Markdown: no wrap change) | prettier    |
| PlantUML                               | 2 spaces | —                              | none        |
| Makefile                               | tabs     | —                              | none        |

- UTF-8, LF line endings, final newline, no trailing whitespace (except Markdown
  line breaks).
- Python: double quotes, type hints on public functions, imports sorted by ruff.
- **Known categories get a type, not plain `str`.** If a value can only be one of a known
  set (regions, roles, data sources, statuses …), define an `Enum` (`StrEnum`) and use it
  in type hints, e.g. `Region.WEST`, not `"west"`.
- Run `npx prettier --check .` and `uv run ruff format --check .` before a PR.

## Testing rules

- Test **vital paths only**: carbon/price calculation, scoring, move decisions,
  fallbacks, security-relevant logic. Do not chase coverage.
- No test needs a live cluster or internet: mock HTTP and the Kubernetes client.
- All tests must pass in CI before merge. Never skip or delete a failing test to
  make CI green — fix the cause.

## Workflow rules

- **Never push to `main`.** Not even small fixes or docs. `main` changes only by
  merging a pull request. And never co-author yourself -- the user is the only author of commits.
- **New feature = new branch** from up-to-date `main`, named `<type>/<short-name>`,
  e.g. `feat/carbon-service`, `docs/initial-docs`, `ci/github-actions`.
- **Big feature = multiple commits on the branch.** Split work into small, logical commits
  (e.g. docs → code → tests → chart). Each commit builds and passes tests on its own. No
  "everything" commits. They are reviewed in the PR.
- Open a PR to `main` and merge with **"Squash and merge"**: one commit per PR on `main`,
  titled like the PR (conventional commit + PR number). Delete the branch after merge
  ([decision 033](docs/decisions/033-squash-merge.md)).
- CI runs on PRs and on merges to `main`; CD (deploy to local k3d) runs on `main`
  via the self-hosted runner.
- Conventional commits: `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`.
- **Write down the "why".** When the user asks why we chose X and not Y (e.g. "why a
  loop and not a CronJob?") and the answer explains a design choice, add it to the docs
  in the same PR: a "Why …" section in the service README, or a new decision file if
  it changes a decision. Answers in chat get lost; the docs are what we present.
- **Docs change in the same PR as the code** (spec, use cases, decisions, diagrams,
  service README).
- All documentation is Markdown; diagrams are PlantUML (`.puml`).
- Keep it simple: no new tool or framework without a decision file.
