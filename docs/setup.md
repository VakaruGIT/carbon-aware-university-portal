# Setup

How to run the portal locally. Overview of the project: [README](../README.md).

## Prerequisites

| Tool                                                              | What for                                                            | Windows                                | macOS                        |
| ----------------------------------------------------------------- | ------------------------------------------------------------------- | -------------------------------------- | ---------------------------- |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | runs the k3d nodes                                                  | `winget install Docker.DockerDesktop`  | `brew install --cask docker` |
| [k3d](https://k3d.io)                                             | local Kubernetes cluster                                            | `winget install k3d.k3d`               | `brew install k3d`           |
| [kubectl](https://kubernetes.io/docs/tasks/tools/)                | talk to the cluster                                                 | `winget install Kubernetes.kubectl`    | `brew install kubectl`       |
| [Helm](https://helm.sh)                                           | deploy charts                                                       | `winget install Helm.Helm`             | `brew install helm`          |
| make                                                              | run project commands                                                | `winget install ezwinports.make`       | built in (Xcode tools)       |
| [uv](https://docs.astral.sh/uv/)                                  | Python tools, tests                                                 | `winget install astral-sh.uv`          | `brew install uv`            |
| [Node.js](https://nodejs.org)                                     | `prettier` format check, React UIs                                  | `winget install OpenJS.NodeJS.LTS`     | `brew install node`          |
| openssl                                                           | random passwords and keys in the `make` targets that create Secrets | included in Git for Windows (Git Bash) | built in                     |
| [mkcert](https://github.com/FiloSottile/mkcert) (optional)        | no browser warning (decision 054)                                   | `winget install FiloSottile.mkcert`    | `brew install mkcert`        |

mkcert on Linux: `sudo apt install mkcert libnss3-tools`. Firefox on macOS also needs
`brew install nss`.

## Run it

Docker Desktop must be running. All commands from the repo root; `make help` lists them.

Local settings go in `.env` (git ignores it): `cp .env.example .env`, then set
`SEED_PASSWORD` (10+ characters, e.g. `adminadmin`). `make` reads it on every run.
Optional: `GROQ_API_KEY` (free key from the Groq console) lets anomaly-service write its
warnings with an LLM; without it the service uses template texts (decision 042).

| Command                   | What it does                                                                                               |
| ------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `make up`                 | start everything that is not running yet: cluster, PostgreSQL, monitoring, all services (first run ~4 min) |
| `make up DEMO=1`          | same, with a 60 s minimum stay between moves instead of 10 min (presentation)                              |
| `make up FORCE=1`         | reinstall and rebuild everything, also what is already running                                             |
| `make deploy SERVICE=<s>` | rebuild one service after a code change and roll it out                                                    |
| `make status`             | nodes with their region and where every pod runs                                                           |
| `make seed`               | the only test data: 300 students, 30 teachers, rooms, classes, logins (decisions 027, 030; about a minute) |
| `make passwords`          | logins: Grafana admin, the portal's first admin and the seed users                                         |
| `make certs`              | optional: trusted HTTPS certificate with mkcert, no browser warning; `FORCE=1` replaces it (decision 054)  |
| `make phone`              | open the portal to a phone on the same Wi-Fi until Ctrl+C, for the QR check-in (decision 040)              |
| `make phone-off`          | remove the phone host names that `make phone` added                                                        |
| `make demo`               | before the talk: moves every 60 s, an AI scan, a demo holiday, the logins, the demo tabs opened            |
| `make demo-off`           | after the talk: live data again, no demo holiday, 10 min between moves                                     |
| `make dev SERVICE=<s>`    | run one service in plain Docker, no Kubernetes                                                             |
| `make down`               | delete the cluster (all data in it is lost)                                                                |

Then: showcase `http://demo.localhost:8080`, Teacher UI `https://teacher.localhost:8443`, Student UI
`https://student.localhost:8443` (self-signed certificate:
accept the browser warning once, or run `make certs`; decisions 025, 054),
Grafana `http://grafana.localhost:8080`.

The steps of `make up` (`cluster-up`, `postgres-up`, `monitoring-up`, `dashboard-up`,
`gateway-up`, `auth-up`) still exist and can be run alone, e.g. after changing a chart's values; they are
not listed by `make help`. To remove one part: `helm uninstall <release> -n <namespace>`.

## Stack

Docker · k3d (local Kubernetes) · Helm · GitHub Actions (CI) + self-hosted runner (CD) ·
Prometheus + Grafana · PostgreSQL · Python 3.12 / FastAPI / SQLAlchemy · React · Energy-Charts API.
