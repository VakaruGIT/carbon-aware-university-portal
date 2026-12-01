# Future work

What the portal does not do yet, and how it would fit the architecture. Everything in the
[spec](spec.md), the [use cases](use-cases.md) and the [roadmap](roadmap.md) is built; this page
holds the rest. Each item gets its decision file, spec line and use case when its step starts
(CLAUDE.md rule 0).

## Portal features

| Feature                   | What it would do                                                                                       | How it fits                                                                                                                                                                                            |
| ------------------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Sensor alarms             | Room sensors (smoke, temperature, motion) raise alarms; the people in the room are warned at once.     | A new **alarm-service**, fed over MQTT. It is **critical** like attendance: an anchor Deployment that never moves for carbon ([decision 037](decisions/037-critical-anchor-deployment.md), spec N4).   |
| Timetable generation      | A solver builds the weekly timetable from courses, rooms and teachers, with no clash for students too. | A **scheduling-service** that runs as deferrable work in green windows, like the AI scan ([decision 048](decisions/048-scan-in-green-windows.md)); it writes classes through the schedule-service API. |
| Notifications             | Urgent messages at once (an alarm), the rest as daily digests (new warnings, holidays).                | A **notification-service** behind a queue: senders publish, it delivers. Digests are deferrable, so they can wait for clean power.                                                                     |
| Student clashes, capacity | Refuse a class that clashes for a student, or a room that is too small.                                | Today only room and teacher overlaps are checked ([decision 032](decisions/032-schedule-on-courses.md)); the solver above would own the rest.                                                          |
| More enrolment actions    | Remove a course enrolment, let a teacher or the student enrol, course capacity.                        | curriculum-service, with the same own-data rules ([decision 036](decisions/036-students-read-own-data.md)).                                                                                            |
| Showcase in the RMO look  | The demo showcase page in the design-system colours and font.                                          | Cosmetic; [decision 034](decisions/034-design-system.md).                                                                                                                                              |

## Platform

| Item            | What it would add                                                      | How it fits                                                                                                                                                                         |
| --------------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| RabbitMQ        | The first asynchronous messages (alarms, notifications).               | Chosen already in [decision 010](decisions/010-rabbitmq-not-kafka.md); stateful, so it stays on the platform node ([decision 007](decisions/007-stateless-moves-stateful-home.md)). |
| KEDA            | Scale queue workers on queue length and on grid carbon.                | Once queues exist; the region-scheduler keeps placement ([decision 011](decisions/011-plain-scheduler-loop.md)).                                                                    |
| Logs (Loki)     | Logs next to metrics and traces in Grafana.                            | A third data source beside Prometheus and Tempo ([decisions 014](decisions/014-monitoring-stack.md), [049](decisions/049-opentelemetry-tracing-tempo.md)).                          |
| Finer moves     | Move single replicas, or keep a share of a service in a second region. | Today a whole Deployment moves, in classes and waves ([decision 045](decisions/045-move-classes-and-staggered-moves.md)); a policy object (CRD) per service.                        |
| Measured energy | Real power readings instead of estimates.                              | On real hardware with power counters: Kepler for pods ([decision 008](decisions/008-energy-estimation-not-kepler.md)); CodeCarbon already measures the AI scan.                     |
| Faster CD       | Deploy only the services a merge changed.                              | A trade-off of [decision 044](decisions/044-cd-pull-and-import.md): today every merge rolls every service once.                                                                     |
| Real regions    | One cluster per region instead of one node per region.                 | The regions are abstract already ([decision 003](decisions/003-k3d-regions-as-node-labels.md)); the scheduler would patch Deployments in several clusters.                          |
