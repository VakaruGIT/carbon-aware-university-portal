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

- [k3d](https://k3d.io) — local Kubernetes cluster: `winget install k3d.k3d`
- [kubectl](https://kubernetes.io/docs/tasks/tools/) — talk to the cluster: `winget install Kubernetes.kubectl`
- make — run project commands: `winget install ezwinports.make`

## Stack

Docker · k3d (local Kubernetes) · Helm · GitHub Actions (CI) + self-hosted runner (CD) ·
Prometheus + Grafana · Python 3.12 / FastAPI · Energy-Charts API.

## Team

Andrei-Flavius Vacaru (Senior Data Scientist)
Dumitru Lunic (Senior Software Engineer)

---
