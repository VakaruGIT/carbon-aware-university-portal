# Diagrams

All diagrams are PlantUML (`.puml`, the source of truth). The PNG files in `png/` are rendered
from them so they can be read on GitHub.

## Render

```sh
docker run --rm -v "$PWD/docs/diagrams:/data" -w /data plantuml/plantuml -tpng -Sdpi=200 -o png "*.puml"
```

Re-render and commit the PNGs whenever a `.puml` changes.

## Use cases

Actors and the architecturally significant use cases (details in [use-cases.md](../use-cases.md)),
in two diagrams: the carbon-aware platform and the university portal. Use cases that run without a
person (the 15 min data poll, the 60 s scheduler loop, the nightly scan) are started by the **Timer**
actor. UC1 and UC2 are drawn as specializations of the abstract (italic) use case "Move workloads to
the best region": the same flow, started by the carbon or by the price signal.

![Use cases 1/2: carbon-aware platform](png/use-case-platform.png)

Source: [use-case-platform.puml](use-case-platform.puml)

![Use cases 2/2: university portal](png/use-case-portal.png)

Source: [use-case-portal.puml](use-case-portal.puml)

## Components

UML components with their provided interfaces (circles): the portal services, then the carbon-aware
platform. CI/CD is in its own sequence diagram below.

![Components 1/2: portal services](png/component-portal.png)

Source: [component-portal.puml](component-portal.puml)

![Components 2/2: carbon-aware platform](png/component-platform.png)

Source: [component-platform.puml](component-platform.puml)

## Deployment

Where things run on the local k3d cluster: the platform node (with PostgreSQL) stays put; the
carbon-aware pods run on the best region node (central in this example) and are moved by the
region-scheduler. All three hosts (`demo`, `teacher`, `grafana.localhost`) go through the k3d load
balancer on `127.0.0.1:8080` and Traefik.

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

Portal flow: JWT login, token check by schedule-service, teacher lookup in people-service.

![Login and class creation](png/seq-login.png)

Source: [seq-login.puml](seq-login.puml)

## Sequence: enrolment and classes on courses (planned)

UC13 (decisions 031, 032): the strict course enrolment rule as one local check in curriculum-service,
a weekly class linked to a course with the overlap check, and why a teacher change is refused
while classes exist.

![Enrolment and classes on courses](png/seq-enrolment.png)

Source: [seq-enrolment.puml](seq-enrolment.puml)

## Sequence: QR check-in (planned)

UC7 (decisions 037, 038): a teacher opens a session (class checked in schedule-service, roster
copied from curriculum-service), the rotating code every 10 s, and a check-in that asks no other
service and checks the code before the database.

![QR check-in](png/seq-check-in.png)

Source: [seq-check-in.puml](seq-check-in.puml)

## Why these diagrams

Each diagram answers one question a reader would ask. Each one stays small on purpose: a diagram
with more than about ten elements was unreadable when we tried it (the first component diagram
had about twenty and many crossing lines). For the same reason the use-case and component views
are split in two (platform and portal): one diagram each had crossing lines and was too wide to
read on an A4 page.

| Diagram                | Question it answers                         | Why it looks like this                                                                                                                                                                                             |
| ---------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Use cases              | Who uses the system and for what?           | One system boundary per diagram; "(planned)" marks what does not exist yet. `include` and `extend` show shared steps (collect data, rank regions) once.                                                            |
| Components             | Which parts exist and how do they talk?     | "Movable" and "Home region" groups match rule 5 (stateless moves, stateful stays). Interfaces show what each service offers. Titled "as built" to avoid overclaiming.                                              |
| Deployment             | Where does each part run?                   | Shows the platform node that never moves and the three region nodes. It is the only diagram that shows the node labels (decision 003) and the load balancer. Calls between services are in the component diagrams. |
| Sequence: region move  | How does a carbon change become a pod move? | UC1/UC2 is the core idea of the project; the anti-flapping checks (decision 006) are visible in the `alt` block.                                                                                                   |
| Sequence: API fallback | What happens when the grid API fails?       | UC3 shows the fail-safe rule: cached values, and no blind move if carbon-service is down.                                                                                                                          |
| Sequence: CI/CD        | How does a merge reach the cluster?         | UC5. The CD half is marked "not built yet" because roadmap step 11 is still open.                                                                                                                                  |
| Sequence: login        | How do services trust each other?           | UC12 shows the pattern every later service reuses: JWT checked locally with a cached public key, token forwarded to the next service (decisions 019, 024).                                                         |

Planned flows are not drawn on purpose: the planned services (attendance, alarm, scheduling) have no
diagram until they exist, because a diagram of code that does not exist goes stale.
