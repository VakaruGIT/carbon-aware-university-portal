# 020. CI: on pull requests, test and build only the services that changed

- Status: Partly superseded by [023](023-ci-node-uis.md) (how services are found); the rest still applies
- Date: 2026-10-26

## Context

Decision 009 runs lint, tests and a Docker build for **every** service on every pull request.
With five services (two of them start a PostgreSQL in Docker for their tests), a PR that only
touches one service, or only docs, still waits for all of them. It gets slower with every new
service, and a red check in an unrelated service blocks a PR that did not touch it.

## Decision

- A first job, `changes`, lists the files the pull request changes (`git diff` against the
  base branch) and outputs the services to check: those with a changed file under
  `services/<name>/`.
- The `python` and `image` jobs run their matrix over that list only. If the list is empty
  (docs-only PR, chart-only PR), both jobs are skipped.
- **All services** are checked when a file that every service depends on changes:
  `.github/workflows/ci.yml` and `deploy/helm/postgres/values.yaml` (its image tag is the
  PostgreSQL the service tests start).
- **Push to `main` (a merged PR) always checks and builds all services**, as before.
- The service list is not written in the workflow any more: every folder in `services/`
  with a `pyproject.toml` is a service. A new service is picked up without editing `ci.yml`.
- `format`, `helm` and `deploy-tests` still run on every PR: they are fast and cover all
  charts at once.

## Why

- **Faster feedback:** a PR on auth-service waits for auth-service only.
- **Main stays fully checked.** A PR's diff can miss an indirect effect (for example a change
  in the Postgres chart that a service test depends on in a way we did not list). Running
  everything after the merge catches that at once.
- **Every image exists for every commit on `main`.** CD (step 11) deploys `image.tag=<sha>`
  for each chart; if `main` built only changed services, the unchanged ones would have no
  image with that tag.
- **Plain `git diff` in a shell step, not a third-party action** (such as
  `dorny/paths-filter`): ten lines of shell, nothing new to trust with repository access, and
  the rule is readable in `ci.yml` itself.
- **Services found from folders:** one place less to forget when a service is added.

## Trade-offs

- If a service depends on a file outside its folder that is not in the "check all" list, a
  PR changing that file does not test the service; the run on `main` will. Add such files to
  the list when they appear.
- Skipped jobs show as "skipped" on the PR. If branch protection later requires the
  `python (…)` checks by name, a skipped one would block the merge; then add a single summary
  job and require that one instead.
- A push to `main` takes as long as before (all services).
