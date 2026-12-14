# Project Specification

## 1. Intent

The **RMO University Portal** is a university portal for the fictional RMO University. It runs on
a Kubernetes platform that moves its workloads to whichever of 3 European regions has the
cleanest and cheapest electricity right now.

Two parts:

- **Carbon-aware platform:** reads live grid data, ranks the regions, moves workloads.
- **University portal:** microservices on top of the platform (people, curricula, timetable,
  QR attendance, and an AI component that detects attendance anomalies).

How it is built, step by step: [roadmap](roadmap.md). Why: [decisions](decisions/README.md).

## 2. Regions

| Region  | Grid followed | Price zone |
| ------- | ------------- | ---------- |
| west    | France        | FR         |
| central | Germany       | DE-LU      |
| south   | Spain         | ES         |

Regions are abstract. Locally each one is a cluster node; in a real cloud each would be its own
cluster ([decision 003](decisions/003-k3d-regions-as-node-labels.md)).

## 3. Features

Every feature below is **done**. What is not built yet: [future work](future-work.md).

### Platform

| ID  | Feature                                                                       | Status |
| --- | ----------------------------------------------------------------------------- | ------ |
| F1  | Collect live carbon intensity per region                                      | done   |
| F2  | Collect live electricity price per region                                     | done   |
| F3  | Rank regions by a combined carbon and price score                             | done   |
| F4  | Move carbon-aware workloads to the best region, without moving back and forth | done   |
| F5  | Demo override: force region values during a presentation                      | done   |
| F6  | Keep working on the last known values when the grid data source fails         | done   |
| F7  | Estimate energy and emissions per workload and region                         | done   |
| F8  | Dashboard: carbon, price, placement, moves, emissions                         | done   |
| F9  | CI: every change is linted, tested and built before merge                     | done   |
| F10 | CD: a merge to `main` is deployed automatically (044)                         | manual |
| F11 | One-command local setup                                                       | done   |

### Portal

| ID  | Feature                                                                                                                       | Status |
| --- | ----------------------------------------------------------------------------------------------------------------------------- | ------ |
| P1  | Log in with a role (student, teacher, admin); each role sees and changes only its own                                         | done   |
| P2  | Manage students and teachers                                                                                                  | done   |
| P3  | Manage rooms and the weekly timetable of classes                                                                              | done   |
| P4  | Web UIs for students, teachers and admins (022, 026, 043, 046, 051)                                                           | done   |
| P5  | Each service keeps its own data                                                                                               | done   |
| P6  | Study programmes with their curricula, semesters and courses                                                                  | done   |
| P7  | Enrol students in their programme and in its courses                                                                          | done   |
| P8  | Holidays: the admin sets breaks (first day, number of days); no classes and no check-in on them (052)                         | done   |
| L1  | QR-code attendance: the teacher shows a code, students check in from their phone                                              | done   |
| L4  | **AI:** detect unusual attendance patterns, explain them, run when power is green, measure the energy of each scan (042, 047) | done   |

## 4. Quality requirements

Each requirement has a check. How it is met is in the linked decision.

| ID  | Quality        | Requirement                                                                                              | Decision |
| --- | -------------- | -------------------------------------------------------------------------------------------------------- | -------- |
| N1  | Sustainability | When another region is clearly better, workloads run there at least 90% of the time (Grafana, 24 h)      | 006      |
| N2  | Sustainability | Every workload in a region shows its estimated emissions (platform node: not counted, it has no region)  | 008      |
| N3  | Availability   | A region move causes zero failed requests                                                                | 006      |
| N4  | Availability   | Critical services (attendance; alarms later) are never scaled down; a replica stays ready during moves   | 055      |
| N5  | Stability      | A Deployment moves at most once per 10 minutes (careful ones: 30); at most 2 moves per scheduler round   | 006, 045 |
| N6  | Responsiveness | A better region is noticed within one minute                                                             | 011      |
| N7  | Freshness      | Grid data is polled every 15 minutes while the source is up; the age of the last poll is always shown    | 005      |
| N8  | Resilience     | Without grid scores the platform makes no move                                                           | 011      |
| N9  | Delivery       | A merge to `main` is live within 15 minutes, with no manual step (not in this public repo: CD is manual) | 044      |
| N10 | Quality        | A failing vital test blocks the merge                                                                    | 009      |
| N11 | Observability  | Every service reports health; every backend service reports metrics and traces                           | 017, 049 |
| N12 | Portability    | Runs on one 16 GB laptop (Linux, macOS, Windows), with no paid services                                  | 003      |
| N13 | Security       | No secrets in the repo; the scheduler may only read and move Deployments                                 | 011      |
| N14 | Licensing      | Energy-Charts attribution is shown in the docs and the dashboard                                         | 005      |
| N15 | Security       | Every portal service checks who is calling and what their role allows                                    | 019, 024 |
| N16 | Security       | One HTTPS entry point; only published routes are reachable; repeated logins are throttled                | 025      |

## 5. Constraints

- Team of 2, work split by microservice.
- The grid data source allows about 2 requests per minute.
- One local machine, no real regions: energy is estimated
  ([decision 008](decisions/008-energy-estimation-not-kepler.md)).

Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0.
