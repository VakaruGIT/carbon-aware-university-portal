# 009. GitHub Actions CI + self-hosted runner CD

- Status: Accepted; the branch flow is replaced by [033](033-squash-merge.md), the CD steps by [044](044-cd-pull-and-import.md)
- Date: 2026-10-20

## Context

CI/CD must run on GitHub. The target cluster runs locally (k3d on a developer PC),
which GitHub-hosted runners cannot reach.

## Decision

- **CI** (`.github/workflows/ci.yml`, GitHub-hosted runner), on every pull request and
  push to `main`: ruff lint, pytest (vital tests), Docker build per service. On
  `main` only, images are pushed to GHCR as `ghcr.io/dumitrulunic/<service>:<sha>`
  and `:latest`.
- **CD** (`.github/workflows/cd.yml`, **self-hosted runner** on the PC running k3d),
  after CI succeeds on `main`: `helm upgrade --install` each chart with
  `image.tag=<sha>`, then wait for the rollout.
- Manual fallback: `make deploy` does the same locally with locally built images.
- Branch flow: feature branch → small commits → PR → merge commit (no squash). Nobody pushes to `main` directly; enable branch protection on `main` (require PR + green CI).

## Why

- Keeps the whole pipeline in GitHub Actions (team preference) while the cluster
  stays local and free.
- Image tag = commit SHA gives traceability from a running pod back to its commit.
- ArgoCD (pull-based GitOps) was considered; rejected for now as one more component
  to run and learn. Can be added later with a new decision.

## Trade-offs

- CD only works while the self-hosted runner's PC is on.
- A self-hosted runner executes workflow code on that PC: only use it with this
  team repo, never for workflows triggered by forks.
- GHCR packages must be public, or k3d needs an image pull secret.
