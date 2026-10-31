# Diagrams

All diagrams are PlantUML (`.puml`, the source of truth). The PNG files in `png/` are rendered
from them so they can be read on GitHub.

## Render

```sh
docker run --rm -v "$PWD/docs/diagrams:/data" -w /data plantuml/plantuml -tpng -Sdpi=200 -o png "*.puml"
```

Re-render and commit the PNGs whenever a `.puml` changes.

## Use cases

Actors and the architecturally significant use cases (details in [use-cases.md](../use-cases.md)).

![Use cases](png/use-case.png)

Source: [use-case.puml](use-case.puml)

## Components

Platform, portal services, data store and monitoring. CI/CD is in its own sequence diagram below.

![Components](png/component.png)

Source: [component.puml](component.puml)

## Deployment

Where things run on the local k3d cluster (PostgreSQL is drawn inside the platform node here; the component diagram shows it as a separate data store): the platform node stays put, the pods of the portal
services run in the best region node and are moved by the region-scheduler.

![Deployment](png/deployment.png)

Source: [deployment.puml](deployment.puml)

## Sequence: region move

How a carbon or price change leads to a pod move between regions.

![Region move](png/seq-region-move.png)

Source: [seq-region-move.puml](seq-region-move.puml)

## Sequence: grid API fallback

What happens when the Energy-Charts API fails.

![API fallback](png/seq-api-fallback.png)

Source: [seq-api-fallback.puml](seq-api-fallback.puml)

## Sequence: CI/CD

From pull request to deploy on the local k3d cluster.

![CI/CD](png/seq-ci-cd.png)

Source: [seq-ci-cd.puml](seq-ci-cd.puml)

## Sequence: teacher login and class creation

Portal flow: JWT login, token check by class-service, teacher lookup in people-service.

![Login and class creation](png/seq-login.png)

Source: [seq-login.puml](seq-login.puml)

## Why these diagrams

Each diagram answers one question a reader would ask. Each one stays small on purpose: a diagram
with more than about ten elements was unreadable when we tried it (the first component diagram
had about twenty and many crossing lines).

| Diagram                | Question it answers                         | Why it looks like this                                                                                                                                                          |
| ---------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Use cases              | Who uses the system and for what?           | Stage boxes separate what exists (Stage 1, 2) from what is planned (Stage 3+). `include` and `extend` show shared steps (collect data, rank regions) once.                      |
| Components             | Which parts exist and how do they talk?     | Two blocks: portal services (stateless, movable) and the carbon-aware platform. This matches rule 5 (stateless moves, stateful stays). Titled "as built" to avoid overclaiming. |
| Deployment             | Where does each part run?                   | Shows the platform node that never moves and the three region nodes. It is the only diagram that shows the node labels (decision 003) and the ingress.                          |
| Sequence: region move  | How does a carbon change become a pod move? | UC1/UC2 is the core idea of the project; the anti-flapping checks (decision 006) are visible in the `alt` block.                                                                |
| Sequence: API fallback | What happens when the grid API fails?       | UC3 shows the fail-safe rule: cached values, and no blind move if carbon-service is down.                                                                                       |
| Sequence: CI/CD        | How does a merge reach the cluster?         | UC5. The CD half is marked "not built yet" because roadmap step 11 is still open.                                                                                               |
| Sequence: login        | How do services trust each other?           | UC12 shows the pattern every later service reuses: JWT checked locally with a cached public key, token forwarded to the next service (decisions 019, 024).                      |

Planned flows are not drawn on purpose: the planned services (attendance, alarm, scheduling) have no
diagram until they exist, because a diagram of code that does not exist goes stale.
