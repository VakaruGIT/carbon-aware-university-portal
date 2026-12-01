# 044. CD: the runner pulls CI's images and imports them into k3d

- Status: Accepted
- Date: 2026-11-21

## Context

Roadmap step 11, spec F10 and N9. [Decision 009](009-ci-cd-github-actions.md) chose CD through a
self-hosted GitHub Actions runner on the PC that runs k3d, deploying with
`helm upgrade --install` and `image.tag=<sha>`. It left one point open: "GHCR packages must be
public, or k3d needs an image pull secret".

Facts today:

- The repository is private, so its GHCR packages are private too.
- CI pushes every service image as `ghcr.io/dumitrulunic/<service>:<sha>` on each push to `main`.
- `make deploy` builds an image on the PC, runs `k3d image import`, then `helm upgrade`. The charts
  use `pullPolicy: IfNotPresent`, so k3d never pulls when the image is already imported.
- Some charts need Secrets that only the Makefile creates (`postgres-*`, `auth-signing-key`,
  `attendance-qr-key`, `groq-api` …).

## Decision

**A workflow `cd.yml` runs on the self-hosted runner after CI succeeds on `main`. It pulls each
image CI built for that commit with the job's own `GITHUB_TOKEN`, imports it into k3d, and rolls
it out with Helm.**

- **Trigger:** `workflow_run` of CI, `completed`, branch `main`, only when CI succeeded. Plus
  `workflow_dispatch`, to deploy again by hand. Never on a pull request. One run at a time
  (`concurrency: cd`, a running deploy is not cancelled).
- **Runner:** labels `self-hosted` and `k3d`, on the PC that runs the cluster. It needs Docker,
  k3d, kubectl, Helm and make, the same tools as `make up`. On Windows the steps run in Git Bash.
- **Images:** for each service, the new Makefile target `make release SERVICE=<name> SHA=<sha>`:
  `docker pull ghcr.io/dumitrulunic/<name>:<sha>`, `k3d image import`, then
  `helm upgrade --install` with `image.repository=ghcr.io/dumitrulunic/<name>`,
  `image.tag=<sha>`, `--reset-then-reuse-values` (keeps choices such as
  `DEMO=1`), `--atomic --wait`. The workflow logs in to GHCR with `GITHUB_TOKEN`
  (`packages: read`), which can read the packages of its own repository.
- **What is deployed:** every folder in `services/` that has a Dockerfile and a chart, in the
  order of `SERVICES` in the Makefile. Then the charts without an image: `gateway` and
  `carbon-dashboard`.
- **What is not:** PostgreSQL, the monitoring stack, the seed Job, and every Secret. They stay with
  `make up` / `make postgres-up` and friends. A deploy that needs a missing Secret fails, and
  `--atomic` keeps the old release running.
- **One command:** all of it is `make release-all SHA=<sha>`. The run fails when a rollout fails;
  GitHub shows it on the commit. `make status` shows the result.

## Why

- **Pull and import, not a pull secret or public packages.** A pull secret needs a personal
  access token stored in the cluster, which expires and belongs to one person. Public packages
  would publish our images while the repository is private. The job's `GITHUB_TOKEN` exists only
  for the run and needs no setup. Importing also matches how `make deploy` already works, so the
  charts need no `imagePullSecrets`.
- **The image CI tested, not a new build.** Building again on the runner could produce a
  different image than the one the tests passed for. Pulling by commit SHA deploys exactly that
  image, and a pod's image tag points back to its commit (decision 009).
- **`--atomic`.** A failed rollout returns to the previous release by itself, so a bad merge does
  not leave the portal half-deployed.
- **Secrets stay manual.** Creating them in CD would put key generation into a workflow; they are
  created once per cluster and never change.
- **The Makefile holds the steps.** `make release` can be run by hand on any OS to check one
  service, and the workflow stays a short loop.

## Trade-offs

- CD works only while the runner's PC and its cluster are on. A missed run is repeated with
  `workflow_dispatch`.
- A self-hosted runner runs workflow code on that PC. Safe here because the repository is private
  and `cd.yml` never runs for a pull request. If the repository becomes public, revisit.
- Every merge deploys every service with the new commit's tag, also unchanged ones, so every
  Deployment rolls once per merge. The rollouts have no downtime (`maxUnavailable: 0`), but the
  run takes a few minutes. Deploying only changed services can come later.
- A merge that needs a new Secret or a new database (a new service) still needs one manual
  `make` target before CD can deploy it.
