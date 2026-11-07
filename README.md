# RMO University Portal

A carbon-aware university portal. Course project — AI Cloud Computing.
**RMO University** is the (fictional) university it is built for; look and logo:
[design system](docs/design-system.md).

A Kubernetes platform that moves its workloads to the European region with the
cleanest and cheapest electricity right now, using live grid data. University portal
microservices (classes, QR attendance, sensor alarms, scheduling, attendance anomaly
detection) are built on top of it.

| Region  | Grid    |
| ------- | ------- |
| west    | France  |
| central | Germany |
| south   | Spain   |

## Architecture documentation

| Topic                                                         | Where                                                                                   |
| ------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Specification: features, non-functional properties            | [docs/spec.md](docs/spec.md)                                                            |
| Architecturally significant use cases (UC1–UC12)              | [docs/use-cases.md](docs/use-cases.md)                                                  |
| Architecture: use-case, component, deployment, sequence (UML) | [docs/diagrams/README.md](docs/diagrams/README.md), PlantUML sources next to the images |
| Architecture decisions (001–024)                              | [docs/decisions/README.md](docs/decisions/README.md)                                    |

Other documents: [roadmap](docs/roadmap.md) (big goal, steps, status),
[project rules](CLAUDE.md) (rules for humans and Claude Code).

### Use cases

![Use cases: carbon-aware platform](docs/diagrams/png/use-case-platform.png)

![Use cases: university portal](docs/diagrams/png/use-case-portal.png)

### Components

![Components: portal services](docs/diagrams/png/component-portal.png)

![Components: carbon-aware platform](docs/diagrams/png/component-platform.png)

The deployment diagram and the sequence diagrams (region move, grid API fallback, CI/CD, login) are on the
[diagrams page](docs/diagrams/README.md).

## Prerequisites

| Tool                                                              | What for                                                        | Windows                                | macOS                        |
| ----------------------------------------------------------------- | --------------------------------------------------------------- | -------------------------------------- | ---------------------------- |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | runs the k3d nodes                                              | `winget install Docker.DockerDesktop`  | `brew install --cask docker` |
| [k3d](https://k3d.io)                                             | local Kubernetes cluster                                        | `winget install k3d.k3d`               | `brew install k3d`           |
| [kubectl](https://kubernetes.io/docs/tasks/tools/)                | talk to the cluster                                             | `winget install Kubernetes.kubectl`    | `brew install kubectl`       |
| [Helm](https://helm.sh)                                           | deploy charts                                                   | `winget install Helm.Helm`             | `brew install helm`          |
| make                                                              | run project commands                                            | `winget install ezwinports.make`       | built in (Xcode tools)       |
| [uv](https://docs.astral.sh/uv/)                                  | Python tools, tests                                             | `winget install astral-sh.uv`          | `brew install uv`            |
| [Node.js](https://nodejs.org)                                     | `prettier` format check, React UIs                              | `winget install OpenJS.NodeJS.LTS`     | `brew install node`          |
| openssl                                                           | random passwords in `make postgres-up` and `make monitoring-up` | included in Git for Windows (Git Bash) | built in                     |

## Quickstart

Docker Desktop must be running. All commands from the repo root; `make help` lists them.

Local settings go in `.env` (git ignores it): `cp .env.example .env`, then set
`SEED_PASSWORD` (10+ characters, e.g. `adminadmin`). `make` reads it on every run.

| Command                   | What it does                                                                                               |
| ------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `make up`                 | start everything that is not running yet: cluster, PostgreSQL, monitoring, all services (first run ~4 min) |
| `make up DEMO=1`          | same, with a 60 s minimum stay between moves instead of 10 min (presentation)                              |
| `make up FORCE=1`         | reinstall and rebuild everything, also what is already running                                             |
| `make deploy SERVICE=<s>` | rebuild one service after a code change and roll it out                                                    |
| `make status`             | nodes with their region and where every pod runs                                                           |
| `make seed`               | the only test data: 300 students, 30 teachers, rooms, classes, logins (decisions 027, 030; about a minute) |
| `make passwords`          | logins: Grafana admin, the portal's first admin and the seed users                                         |
| `make phone`              | open the portal to a phone on the same Wi-Fi until Ctrl+C, for the QR check-in (decision 040)              |
| `make dev SERVICE=<s>`    | run one service in plain Docker, no Kubernetes                                                             |
| `make down`               | delete the cluster (all data in it is lost)                                                                |

Then: showcase `http://demo.localhost:8080`, Teacher UI `https://teacher.localhost:8443`, Student UI
`https://student.localhost:8443` (self-signed certificate:
accept the browser warning once; decision 025),
Grafana `http://grafana.localhost:8080`.

The steps of `make up` (`cluster-up`, `postgres-up`, `monitoring-up`, `dashboard-up`,
`gateway-up`, `auth-up`) still exist and can be run alone, e.g. after changing a chart's values; they are
not listed by `make help`. To remove one part: `helm uninstall <release> -n <namespace>`.

## Stack

Docker · k3d (local Kubernetes) · Helm · GitHub Actions (CI) + self-hosted runner (CD) ·
Prometheus + Grafana · PostgreSQL · Python 3.12 / FastAPI / SQLAlchemy · Energy-Charts API.

## Team

Andrei-Flavius Vacaru ("Andrei", Senior Data Scientist)
Dumitru Lunic ("Dima", Senior Software Engineer)

---

Data: Energy-Charts.info (Fraunhofer ISE); prices: Bundesnetzagentur | SMARD.de; CC BY 4.0.
