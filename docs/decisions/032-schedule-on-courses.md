# 032. schedule-service: classes belong to a course, no overlaps, 180-minute sessions

- Status: Accepted; who may write a class is narrowed by [050](050-teachers-write-own-classes.md); holidays added by [052](052-holidays.md)
- Date: 2026-11-04
- Changes [decision 021](021-class-service.md): the teacher of a class now comes from its course
  ([decision 031](031-curriculum-service.md)), not from the client.

## Context

A class in schedule-service today is a free weekly slot: a name, a `teacher_id`, a room, a
weekday and times. With curriculum-service (decision 031) a class must belong to a **course** (one
subject taught in one semester by one teacher), so the timetable shows which course a session is
for and which students attend it. Today two classes can also use the same room or teacher at the
same time, which a timetable must not allow.

## Decision

- **Every class belongs to a course.** A class is `course_id`, `room_id`, `weekday`,
  `start_time`, `end_time`. On create, schedule-service asks curriculum-service
  `GET /courses/{id}` with the caller's token (the pattern of the teacher check today) and copies
  the course's `teacher_id` and `semester_id` onto the class.
  - unknown course → `422 unknown_course`; curriculum-service down or slow → `503`;
  - the client never sends `teacher_id` (it comes from the course); `name` is dropped (the
    subject name is in curriculum-service);
  - `PATCH` may change room, weekday and times, not the course.
  - The teacher check against people-service goes away: curriculum-service already checked the
    teacher of the course.
- **No overlaps within a semester.** A create or change that overlaps another class of the same
  semester on the same weekday is refused: same room → `409 room_busy`, same teacher →
  `409 teacher_busy`. Times overlap when `start < other.end and other.start < end`. Student
  clashes are not checked by the API (the seed builds clash-free weeks per programme); room
  capacity is not checked (later, smart scheduling).
- **Sessions of 180 minutes** in three daily slots, Monday to Friday: 08:00–11:00, 11:30–14:30,
  15:00–18:00 (15 slots a week). This is the rule of the seed and of the smart scheduler later;
  the API still accepts any `HH:MM` times.
- **Two sessions per course per week.** A student with 6 courses has 12 sessions a week, 1 to 3
  on a day.
- **Old classes are deleted** by the migration that adds `course_id` (they have none and are
  seed data only); `make seed` creates 120 new ones (60 courses × 2) in the 20 rooms, without a
  clash for any room, teacher or programme cohort.
- New filters: `GET /classes?course_id=…&semester_id=…&teacher_id=…&room_id=…&weekday=…`
  (`course_id` is what curriculum-service uses for the teacher-change check).

## Why

- **Course, not subject.** The same subject runs again in later semesters, maybe with another
  teacher; a class belongs to one run of a subject, which is a course.
- **Teacher copied, not looked up per read.** Lists and the overlap check need the teacher on
  every row; asking curriculum-service per row would make reads depend on it. The copy cannot go
  stale because curriculum-service refuses a teacher change while classes exist (decision 031).
- **Overlap check in the API.** A wrong timetable must not be possible through any client, not
  only through the seed.
- **Fixed slots only in the seed.** The smart scheduler may later use other slot sizes; the API
  should not need a change for that.

## Trade-offs

- Creating a class now needs curriculum-service to be up (reads do not).
- Breaking API change for `/classes` (`name` and `teacher_id` gone, `course_id` required);
  acceptable while no UI uses classes yet.
- Student clashes are only avoided by the seed; a hand-made class can still clash for a cohort.
- No capacity check: 40 students can be put into a 24-seat room until smart scheduling exists.
