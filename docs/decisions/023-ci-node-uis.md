# 023. CI: check and build web UIs next to the Python services

- Status: Accepted
- Date: 2026-10-27

## Context

Roadmap step 18a, a small step before the Teacher UI (step 18). CI (decisions 009
and 020) treats every folder in `services/` that contains a `pyproject.toml` as a Python
service: it runs `uv sync`, `ruff` and `pytest`, then builds the image. A UI is a Node project
(`package.json`, `npm`), so as things stand CI would skip it, or fail on it. The rule "every
folder with a `pyproject.toml` is a service" is in decision 020; changing it needs a new
decision (CLAUDE.md architecture rule 1: accepted decisions are superseded, not rewritten).

## Decision

This decision **supersedes decision 020**. Everything in 020 stays in force and is repeated
here; only how projects are found changes.

- **Two kinds of project in `services/`:**
  - Python service: has a `pyproject.toml`.
  - Node UI: has a `package.json` and commits its `package-lock.json`.
- **Carried over from 020, now for both kinds:** on a PR only the folders with changed files
  are checked; **all** are checked when `.github/workflows/ci.yml` or
  `deploy/helm/postgres/values.yaml` change; a push to `main` checks and builds all; `format`,
  `helm` and `deploy-tests` run on every PR.
- The `changes` job outputs **three lists**: `python`, `node` and `services` (the union).
- **Job `python (<service>)`:** runs only `if` the `python` list is not empty (an empty matrix
  fails a job, it does not skip it). Steps as before.
- **New job `node (<ui>)`:** runs only `if` the `node` list is not empty. Steps:
  `actions/setup-node` (Node 22, npm cache with `cache-dependency-path:
services/<ui>/package-lock.json`), then in `services/<ui>`: `npm ci`, `npm run typecheck`,
  `npm test`. These two npm scripts are required in every UI's `package.json`; the UI is
  otherwise free to choose its tools. Prettier is still checked once for the whole repository by
  the `format` job.
- **Job `image (<name>)`:** matrix over the `services` list; builds `services/<name>/Dockerfile`
  (every project, Python or Node, must have one) and, on `main`, pushes `ghcr.io/dumitrulunic/<name>` as before. It needs `changes`, `python`
  and `node`. GitHub skips a job whose needed job was skipped, so `image` has its own guard:
  `!cancelled()`, `changes` succeeded, the `services` list is not empty, and neither `python`
  nor `node` ended with `failure`. A skipped `python` or `node` therefore does not stop the
  images.
- **`cancel-in-progress` only for pull requests.** A newer push to `main` no longer cancels a
  run that is already running, and may be in the middle of a `docker push`. A run still
  queued is replaced by the next push; that run checks and builds everything too.
- If both files exist in one folder, both jobs run for it.

## Why

- **One rule for every project kind, found by file.** As in decision 020, a new UI is checked
  without editing `ci.yml`.
- **A separate `node` job, not a step inside `python`.** The tools, caches and failures differ;
  a failing `npm test` must not be hidden in a Python job, and each job stays readable.
- **Required script names (`typecheck`, `test`), not the workflow knowing each tool.** The
  workflow stays the same when a UI changes its test runner.
- **Images for UIs on `main` too.** CD (roadmap 11) deploys `image.tag=<sha>` for every chart;
  a UI without an image for that tag would break the deploy.
- **Explicit job guards, not defaults.** GitHub fails a matrix with no values and skips jobs
  that need a skipped job; writing the guards in the workflow (and here) avoids red checks on
  every PR without a UI.
- **Before the Teacher UI code.** Step 18 can then be checked by CI from its first commit, which
  the testing rules require ("all tests must pass in CI before merge").

## Trade-offs

- With no UI in the repository yet, the `node` job is skipped. It runs for the first time on the
  Teacher UI's pull request. Until then the `changes` job's shell step was tried locally against
  folders with `package.json` and `pyproject.toml` (nine scenarios) and the YAML checked with
  `actionlint`.
- The shared-file list is still short; a change to a UI's shared files (for example the root
  `.prettierrc.json`) is only caught by the `format` job and by the run on `main`.
- One more job in the workflow to maintain; `ci.yml` grows by about thirty lines.
- The Node version is pinned in the workflow's `node` job (`npm` is the one shipped with that
  Node); it must be kept equal to the UI's Dockerfile by hand.
