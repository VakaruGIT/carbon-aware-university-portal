# Carbon-aware University Portal

A carbon-aware university portal for the fictional RMO University ("RMO University Portal" in the
app). Course project for AI Cloud Computing, MSc Engineering Responsible AI Systems, IMC Krems.

A Kubernetes platform moves the portal's services to whichever of three European regions has the
cleanest and cheapest electricity right now, using live grid data. On top of it run the portal's
microservices: people, curricula, timetable, QR attendance, and an AI component that warns teachers
about unusual attendance.

| Region  | Grid    |
| ------- | ------- |
| west    | France  |
| central | Germany |
| south   | Spain   |

![Use cases](docs/diagrams/png/use-case/use-case.png)

## Documentation

- [Specification](docs/spec.md): features and quality requirements
- [Use cases](docs/use-cases.md): the six that shape the architecture
- [Diagrams](docs/diagrams/README.md): use cases, activities, components, deployment
- [Decisions](docs/decisions/README.md): why we built it this way
- [Roadmap](docs/roadmap.md): steps and status · [Future work](docs/future-work.md): not built yet
- [Setup](docs/setup.md): run it locally ·
  [Design system](docs/design-system.md): look and logo

## Run it

With Docker running: `cp .env.example .env`, set `SEED_PASSWORD`, then `make up` and `make seed`.
Tools, commands and addresses: [docs/setup.md](docs/setup.md).

## Team

Built by two people, work split by microservice:

- Andrei-Flavius Văcaru ([@VakaruGIT](https://github.com/VakaruGIT))
- Dumitru Lunic ([@dumitrulunic](https://github.com/dumitrulunic))

This repository continues the original team repository with its full commit history.

---

Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0.
