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
