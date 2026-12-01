# Architecturally Significant Use Cases

The six use cases that shape the architecture most. Each one names what the actor wants and
which structural choice it forces. How the system does it is in the
[activity diagrams](diagrams/README.md) and the [decisions](decisions/README.md).

Overview: [use-case diagram](diagrams/png/use-case/use-case.png).

The two parts are one system. UC1 moves the portal's own services (UIs, auth, people,
curriculum, schedule, attendance, anomaly) to the best region; only the attendance anchor and the
data stay put. UC10 waits for a clean region before its scan. Both include the shared step
_Rank regions by live grid data_ of the carbon-aware platform. The IDs stay fixed, so links to
them stay valid.

| Use case                                      | Actor            | Status | Spec      | Decisions                         |
| --------------------------------------------- | ---------------- | ------ | --------- | --------------------------------- |
| UC1 Move workloads to the cleanest region     | Timer            | done   | F1–F4, F6 | 003, 005, 006, 007, 011, 037, 045 |
| UC6 Monitor carbon, cost and placement        | Operator         | done   | F7, F8    | 008, 014                          |
| UC12 Create a class                           | Teacher          | done   | P1–P3     | 019, 024, 032, 050                |
| UC13 Enrol a student in a course              | Admin            | done   | P6, P7    | 031, 032                          |
| UC7 Take attendance with a QR code            | Teacher, Student | done   | L1        | 037, 038, 039, 040, 041, 052      |
| UC10 Get warned about unusual attendance (AI) | Teacher          | done   | L4        | 042                               |

## UC1 — Move workloads to the cleanest region

- **Goal:** the portal runs where electricity is cleanest and cheapest right now.
- **Actors:** Timer (starts it), Grid data API (supplies the data), Kubernetes (runs the move).
- **Result:** carbon-aware services run in the best region; critical and stateful parts stay put.
- **Shapes the architecture:** regions as labelled nodes, one scheduler that owns placement,
  stateless services that can move with no downtime, a database that never moves.
- **Quality:** N1, N3, N5, N8. **Activity:** [UC1](diagrams/png/activity/activity-uc1-move.png).

## UC6 — Monitor carbon, cost and placement

- **Goal:** the operator sees where each workload runs, why, and what it emits.
- **Actor:** Operator.
- **Result:** one dashboard with carbon, price, placement, moves and estimated emissions.
- **Shapes the architecture:** every service reports metrics; energy is estimated, since local
  hardware cannot measure it (decision 008).
- **Quality:** N2, N7, N11. **Activity:** [UC6](diagrams/png/activity/activity-uc6-monitor.png).

## UC12 — Create a class

- **Goal:** a teacher adds a weekly class to the timetable.
- **Actor:** Teacher (includes: log in).
- **Result:** the class is stored, linked to an existing course and room; the teacher is copied from the course.
- **Shapes the architecture:** how services trust each other (every service checks the login
  itself) and how one service uses another's data (through its API, never its database). Every
  later service reuses this pattern.
- **Quality:** N15, N16. **Activity:** [UC12](diagrams/png/activity/activity-uc12-class.png).

## UC13 — Enrol a student in a course

- **Goal:** an admin enrols a student only in courses of their programme and semester.
- **Actor:** Admin (includes: log in).
- **Result:** the enrolment is stored; the course's classes appear in the student's week.
- **Shapes the architecture:** data that one rule needs together (programme, subject, semester,
  course) lives in one service, so the rule is a local check, not calls to three services.
- **Quality:** N15. **Activity:** [UC13](diagrams/png/activity/activity-uc13-enrol.png).

## UC7 — Take attendance with a QR code

- **Goal:** the teacher knows who is in class; a student proves they are there.
- **Actors:** Teacher (shows the code, sees who is present), Student (scans and checks in). Both
  include: log in.
- **Result:** check-ins are stored; the teacher sees present and missing students.
- **Shapes the architecture:** attendance is **critical**: it is never moved away completely for
  carbon (decision 037), and a check-in depends on no other service (decision 038), because a
  whole class checks in within the same minute.
- **Quality:** N4, N15. **Activity:** [UC7](diagrams/png/activity/activity-uc7-attendance.png).

## UC10 — Get warned about unusual attendance (AI)

- **Goal:** a teacher learns early which students are drifting away (sudden absences, unusual
  patterns), without checking lists by hand.
- **Actor:** Teacher.
- **Result:** a list of flagged students with the reason, for the teacher's own courses.
- **Shapes the architecture:** the AI component (decision 042). It is deferrable work that waits
  for green electricity, it reads attendance only through the attendance API, and an outside LLM
  sees numbers only, never who they belong to.
- **Quality:** N1, N15. **Activity:** [UC10](diagrams/png/activity/activity-uc10-anomaly.png).

## Not listed

Features not built yet (sensor alarms, timetable generation, notifications) are in
[future work](future-work.md); each gets a use case when its step starts. The price trigger is part of UC1;
the grid API fallback (N7/N8), the demo override (F5) and delivery (F9, F10) are requirements
that do not change the structure on their own.
