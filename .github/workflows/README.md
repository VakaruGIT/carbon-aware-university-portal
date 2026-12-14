# GitHub Actions — CI and CD

Roadmap step 10 (done early, before step 5). Decision:
[009 — CI/CD with GitHub Actions](../../docs/decisions/009-ci-cd-github-actions.md),
[023 — web UIs next to the Python services](../../docs/decisions/023-ci-node-uis.md)
(replaces [020](../../docs/decisions/020-ci-affected-services-only.md), whose rules it keeps).

CI checks every change automatically on GitHub's servers. CD (step 11) deploys `main` to the local
k3d cluster through a self-hosted runner: see [CD](#cd-cdyml-decision-044) below. In this public
repository CD starts by hand only (`workflow_dispatch`), because no self-hosted runner is
registered; an automatic run would wait in the queue.

## When it runs

| Event                      | What runs                                                                                |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| pull request to `main`     | all checks + Docker build (image not pushed), **service jobs only for changed services** |
| push to `main` (PR merged) | all checks + Docker build + **push to GHCR**                                             |

A new push to the same PR cancels the older, still-running check.

## Jobs (`ci.yml`)

| Job                  | Steps                                                                                                             | Fails when                                                                  |
| -------------------- | ----------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `changes`            | `git diff` against the PR base → lists `python`, `node` and `services` to check                                   | never (it only decides)                                                     |
| `format`             | `npx prettier --check .`                                                                                          | Markdown / YAML / JSON not formatted                                        |
| `helm`               | `helm lint` every chart in `deploy/helm/`                                                                         | a chart is broken                                                           |
| `deploy-tests`       | `uv sync` → `ruff check` → `ruff format --check` (also `deploy/demo`) → `pytest` in `deploy/tests/`               | a chart or `values.yaml` breaks a rule (placement, ServiceMonitor, secrets) |
| `python (<service>)` | `uv sync` → `ruff check` → `ruff format --check` → `pytest`                                                       | lint error, unformatted code, failing test                                  |
| `node (<ui>)`        | `npm ci` → `npm run typecheck` → `npm test` in `services/<ui>`                                                    | type error, failing test (a UI must define both scripts)                    |
| `image (<service>)`  | `docker build` of `services/<name>/Dockerfile` (needed for Python and Node projects); on `main` also push to GHCR | Dockerfile does not build                                                   |

`python`, `node` and `image` run once per project (a matrix). The matrix is not written in
`ci.yml`: a folder in `services/` with a `pyproject.toml` is a Python service, one with a
`package.json` is a Node UI (it commits its `package-lock.json`), so a new one is checked
without editing the workflow. `python` and `node` are skipped when their list is empty (an
empty matrix would fail). `image` builds every checked project and starts unless `python` or
`node` failed; a skipped one does not stop it.

## Which projects a run checks (decisions 020, 023)

| Change                                                                      | jobs run for              |
| --------------------------------------------------------------------------- | ------------------------- |
| PR touches files in `services/auth-service/`                                | auth-service only         |
| PR touches files in a UI folder such as `services/teacher-ui/`              | that UI (`node`, `image`) |
| PR touches only docs, charts, the Makefile …                                | no service (skipped)      |
| PR touches `.github/workflows/ci.yml` or `deploy/helm/postgres/values.yaml` | everything                |
| push to `main` (a merged PR)                                                | everything                |

`format`, `helm` and `deploy-tests` run on every PR. The `changes` job prints its choice in
the log (`python`, `node`, `services`). Why `main` still checks everything: decision 020 (kept
in 023). A newer push cancels a running PR check, but not a run on `main` that is already
running (it may be pushing images); a queued one is replaced by the next push.

## Images (GHCR)

On `main` only, each service image is pushed as:

```
ghcr.io/vakarugit/<service>:<commit-sha>
ghcr.io/vakarugit/<service>:latest
```

- Login uses the built-in `GITHUB_TOKEN`; no secrets to create.
- The workflow gets `packages: write` only in the `image` job; all other jobs are read-only.
- The packages are **private**, like the repository. CD pulls them with the job's own
  `GITHUB_TOKEN` and imports them into k3d, so the cluster needs no pull secret (decision 044).

## Reading a failed run

1. Open the PR → **Checks** tab (or the red ✗ next to a commit).
2. Click the failed job → the failed step is expanded with its log.
3. Fix locally with the same command, e.g.:

| Failed step  | Run locally (in the service folder for Python) |
| ------------ | ---------------------------------------------- |
| prettier     | `npx prettier --write .` (repo root)           |
| ruff check   | `uv run ruff check --fix .`                    |
| ruff format  | `uv run ruff format .`                         |
| pytest       | `uv run pytest`                                |
| typecheck    | `npm run typecheck` (in the UI folder)         |
| npm test     | `npm test` (in the UI folder)                  |
| helm lint    | `helm lint deploy/helm/<service>`              |
| deploy-tests | `uv run pytest` in `deploy/tests/`             |
| docker build | `make dev SERVICE=<service>`                   |

The `python (<service>)` jobs of the services with a database (auth, people, schedule, curriculum,
attendance, anomaly) and the `deploy-tests` job start throwaway Docker containers (PostgreSQL),
which the GitHub runner provides; the first run pulls the image. The `deploy-tests` job also runs
`promtool` from a pinned Prometheus image through Docker.

Never skip or delete a failing test to make CI green (CLAUDE.md testing rules).

## CD (`cd.yml`, [decision 044](../../docs/decisions/044-cd-pull-and-import.md))

After CI succeeds on `main`, `cd.yml` runs on a **self-hosted runner** on the PC with the k3d
cluster. For each service it pulls the image CI just built
(`ghcr.io/vakarugit/<service>:<sha>`), imports it into k3d and rolls it out with Helm
(`make release SERVICE=<name> SHA=<sha>`, `--atomic`). Then it applies the `gateway` and
`carbon-dashboard` charts. PostgreSQL, monitoring, the seed and all Secrets stay with `make up`.
It never runs for a pull request; `workflow_dispatch` deploys again by hand.

### Set up the runner (once, on the PC with the cluster)

1. `make up` works on this PC (Docker, k3d, kubectl, Helm 3.14 or newer, make; Git Bash on
   Windows).
2. GitHub → repository **Settings → Actions → Runners → New self-hosted runner**: pick the OS
   and follow the commands shown there (download, `./config.sh` with the one-time token).
3. When `config.sh` asks for labels, add `k3d`.
4. Start it: `./run.sh` (or install it as a service with `./svc.sh install`, Linux and macOS).
5. Check: the runner shows **Idle** in the settings page; **Actions → CD → Run workflow** deploys
   the newest `main`.

The token from step 2 is used once and never stored in the repo.

## Branch protection (GitHub setting)

Settings → Branches → rule for `main`: require a pull request and require the CI checks to pass.
Then a red CI blocks the merge button (spec N10, decision 009).
