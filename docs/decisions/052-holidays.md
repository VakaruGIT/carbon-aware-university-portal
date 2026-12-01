# 052. Holidays: the admin sets them, the timetable and the check-in follow

- Status: Accepted
- Date: 2026-12-01
- Adds holidays to schedule-service ([decision 032](032-schedule-on-courses.md)) and a check to
  the session open of attendance-service ([decision 038](038-attendance-service.md)).

## Context

Every class repeats weekly between the semester's first and last day (decision 035). A university
has days without classes (winter break, public holidays), but the portal showed classes on them,
and a teacher could open a check-in on them.

## Decision

1. **schedule-service owns holidays**, next to the weekly classes they cancel: table `holidays`
   (`name`, `start_date`, `end_date`), migration `0003`. The API takes a **first day and a number
   of days** (1 to 60) and also returns `end_date`:
   - `GET /holidays` (any login): all holidays by first day; `?date=YYYY-MM-DD` gives only those
     that cover that day.
   - `POST /holidays`, `PATCH /holidays/{id}`, `DELETE /holidays/{id}`: admin only
     ([decision 050](050-teachers-write-own-classes.md)).
   - The gateway publishes `/api/schedule/holidays`.
2. **Student timetable:** it reads the holidays with the week and shows a holiday day as "Holiday"
   with the holiday's name and no classes, in the week and the month view.
3. **Check-in:** when a teacher opens a session, attendance-service asks schedule-service
   `GET /holidays?date=<today>` together with the class it already reads. A holiday gives
   `409 holiday` with the name; the teacher UI shows it.
4. **Admin UI:** a Holidays tab: the list, a form with name, first day (date picker) and number of
   days, and Delete.

## Why

- Holidays change the timetable, and schedule-service owns the timetable (decision 001: each
  service owns its data); curriculum-service owns semesters but not what happens on a day.
- First day plus a number of days is how a break is announced ("winter break, 14 days from
  21 December"). One row per break, not one per day.
- The check-in asks schedule-service already, so one more read adds no new dependency. "Today" is
  the UTC date: classes run 08:00–18:00, when the UTC date and the campus date are the same.

## Trade-offs

- Weekends inside a break count as days of it; a 14-day break from a Monday ends on a Sunday.
- Holidays may overlap; that is harmless (a day is a holiday if any holiday covers it).
- The AI scan needs no change: no session is held on a holiday, so the day has no records.
