# 033. Squash merge into `main`

- Status: Accepted
- Date: 2026-11-04

Replaces the branch-flow line of [009](009-ci-cd-github-actions.md) ("merge commit (no squash)");
the rest of 009 stays.

## Context

With merge commits every small commit of a PR lands on `main`: PR #34 alone brought 11. The
history of `main` gets long and hard to read, and one feature is spread over many commits.

## Decision

- Every PR is merged into `main` with **"Squash and merge"**: one commit per PR on `main`.
- The squash commit's title is the PR title, a conventional commit (`feat: …`, `docs: …`) with
  the PR number, e.g. `feat: curriculum-service … (#34)`.
- On the branch, work still goes in small, logical commits (docs → code → tests → chart), so a
  PR can be reviewed commit by commit. They stay readable in the PR on GitHub after the merge.
- Branch deleted after merge. Nobody pushes to `main` directly (unchanged).
- Old history is not rewritten: PRs up to #33 keep their merge commits.

## Why

- One commit per feature on `main`: `git log` reads like the roadmap, and one revert undoes a
  whole feature.
- Small commits keep their value where it is needed, during review.
- Rewriting the old history was rejected: it changes every commit hash and breaks every clone
  and open branch.

## Trade-offs

- `git blame` on `main` shows the squash commit, not the small commit; the PR link in the title
  leads to the details.
- A branch that continues after a squash merge must be rebased on `main` (its old commits are not
  in `main` by hash).
