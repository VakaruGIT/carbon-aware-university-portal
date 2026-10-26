# Carbon-aware University Portal

Course project — AI Cloud Computing.

A Kubernetes platform that moves its workloads to the European region with the
cleanest and cheapest electricity right now, using live grid data. University portal
microservices (classes, QR attendance, sensor alarms, scheduling, attendance anomaly
detection) are built on top of it.

| Region  | Grid    |
| ------- | ------- |
| west    | France  |
| central | Germany |
| south   | Spain   |

## Documentation

- [Roadmap](docs/roadmap.md) — big goal, small steps, current status
- [Specification](docs/spec.md) — features and non-functional requirements
- [Use cases](docs/use-cases.md) — architecturally significant use cases
- [Architecture decisions](docs/decisions/README.md)
- [Diagrams](docs/diagrams/) — PlantUML: use cases, components, sequences
- [Project rules](CLAUDE.md) — rules for humans and Claude Code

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

## Stack

Docker · k3d (local Kubernetes) · Helm · GitHub Actions (CI) + self-hosted runner (CD) ·
Prometheus + Grafana · PostgreSQL · Python 3.12 / FastAPI / SQLAlchemy · Energy-Charts API.

## Team

Andrei-Flavius Vacaru (Senior Data Scientist)
Dumitru Lunic (Senior Software Engineer)

---

Data: Energy-Charts.info (Fraunhofer ISE); prices: Bundesnetzagentur | SMARD.de; CC BY 4.0.
