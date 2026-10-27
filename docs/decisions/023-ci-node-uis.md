# 023. CI: check and build web UIs next to the Python services

- Status: Proposed
- Date: 2026-10-27

## Context

Roadmap step 18a, a small step before the Teacher UI (step 18, decision 022). CI (decisions 009
and 020) treats every folder in `services/` that contains a `pyproject.toml` as a Python
service: it runs `uv sync`, `ruff` and `pytest`, then builds the image. A UI is a Node project
(`package.json`, `npm`), so as things stand CI would skip it, or fail on it. Decision 020 also
fixed _how services are found_; adding UIs changes that rule, so it needs its own decision
(CLAUDE.md architecture rule 1: accepted decisions are superseded, not rewritten).

## Decision

This decision **supersedes the service-discovery rule of decision 020** ("every folder with a
`pyproject.toml` is a service"). The rest of 020 (only changed services on PRs, everything on
`main`, the "shared file" list) stays in force and now applies to both kinds.

- **Two kinds of project in `services/`:**
  - Python service: has a `pyproject.toml`.
  - Node UI: has a `package.json`.
- The `changes` job outputs **three lists**: `python`, `node` and `services` (the union, used
  for images). The same rules as before choose what is in them: on a PR the folders with changed
  files; all of them when `.github/workflows/ci.yml` or `deploy/helm/postgres/values.yaml`
  change; on a push to `main` all of them.
- **New job `node (<ui>)`**, one per Node folder: `actions/setup-node` (Node 22, npm cache),
  `npm ci`, `npm run typecheck`, `npm test`. These two npm scripts are required in every UI's
  `package.json`; the folder is otherwise free to choose its tools. Prettier is still checked
  once for the whole repository by the `format` job.
- `python (<service>)` runs only for the `python` list.
- **`image (<name>)`** runs for the `services` list. It starts after the `python` and `node`
  jobs did not fail (a skipped job is fine). It builds `services/<name>/Dockerfile` and, on
  `main`, pushes `ghcr.io/dumitrulunic/<name>` as before.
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
- **Before the Teacher UI code.** Step 18 can then be checked by CI from its first commit, which
  the testing rules require ("all tests must pass in CI before merge").

## Trade-offs

- With no UI in the repository yet, the `node` job is skipped. It runs for the first time on the
  Teacher UI's pull request. Before merging this decision's change, the selection script is
  tried locally against folders with `package.json` and `pyproject.toml`.
- The shared-file list is still short; a change to a UI's shared files (for example the root
  `.prettierrc.json`) is only caught by the `format` job and by the run on `main`.
- One more job in the workflow to maintain; `ci.yml` grows by about thirty lines.
- Node and `npm` versions are pinned in the workflow; they must be kept equal to the UI's
  Dockerfile by hand (the UI's README says which versions).
