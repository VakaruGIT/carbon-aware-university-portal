# Diagrams

All diagrams are PlantUML (`.puml`, the source of truth) and share one look,
[rmo-style.iuml](rmo-style.iuml). The PNG files in `png/` are rendered from them so they can be read
on GitHub.

## Render

```sh
docker run --rm -v "$PWD/docs/diagrams:/data" -w /data plantuml/plantuml -tpng -Sdpi=200 -o png "*.puml"
docker run --rm -v "$PWD/docs/diagrams:/data" -w /data/activity plantuml/plantuml -tpng -Sdpi=200 -o ../png/activity "*.puml"
docker run --rm -v "$PWD/docs/diagrams:/data" -w /data/use-case plantuml/plantuml -tpng -Sdpi=200 -o ../png/use-case "*.puml"
```

Re-render and commit the PNGs whenever a `.puml` changes.

## Use cases

Who uses the system, and for what: the six [use cases](../use-cases.md) on one page (source in
[use-case/](use-case/)). Lines join an actor to a use case; `include` marks a shared step: "Log in"
in the portal, "Rank regions by live grid data" for UC1 and UC10. The note links the two parts:
UC1 moves the portal's own services.

![Use cases](png/use-case/use-case.png)

Then one activity diagram per use case (sources in [activity/](activity/)): each lane is an actor or a
service, each diamond a decision the architecture must support. Activity diagrams, not sequence
diagrams: a use case is a flow with choices, and lanes show who does what without API calls.

![UC1 Move workloads to the cleanest region](png/activity/activity-uc1-move.png)

![UC6 Monitor carbon, cost and placement](png/activity/activity-uc6-monitor.png)

![UC12 Create a class](png/activity/activity-uc12-class.png)

![UC13 Enrol a student in a course](png/activity/activity-uc13-enrol.png)

![UC7 Take attendance with a QR code](png/activity/activity-uc7-attendance.png)

![UC10 Get warned about unusual attendance (AI)](png/activity/activity-uc10-anomaly.png)

## Components

UML components with provided interfaces (circle) and required interfaces (half circle): the portal
in two views (how users reach the services; which service uses which), then the carbon-aware
platform.

![Components 1a/2: portal, how users reach the services](png/component-portal-entry.png)

![Components 1b/2: portal, which service uses which](png/component-portal-services.png)

![Components 2/2: carbon-aware platform](png/component-platform.png)

## Deployment

Where things run on the local k3d cluster: the platform node (monitoring, carbon-service,
region-scheduler, PostgreSQL) never moves; the carbon-aware services run on the best region node
(central in this example) and are moved by the region-scheduler; the attendance anchor stays in its
region (decision 037).

![Deployment](png/deployment.png)

## Why these diagrams

| Diagram    | Question it answers                     | Why it looks like this                                                                                                     |
| ---------- | --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Use cases  | Who uses the system, and for what?      | One page, two system boundaries linked by shared steps and a note; plain lines from actors.                                |
| Activity   | How does each key use case run?         | Lanes show who does what, diamonds show the decisions; no message syntax, paths or timing, so it stays readable.           |
| Components | Which parts exist and how do they talk? | Interfaces show what each service offers and needs; `<<carbon-aware>>` marks what moves; panels keep lines from crossing.  |
| Deployment | Where does each part run?               | Two panels: how users reach the portal, and what moves while the data stays. The only diagram with nodes and their labels. |

Each diagram stays small on purpose: diagrams with about twenty elements and crossing lines were
unreadable, so larger views are split into panels.
