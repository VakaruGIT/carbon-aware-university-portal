import { useSearchParams } from "react-router";

import { Button } from "@/components/ui/button";
import type { PageProps } from "@/lib/pages";
import { cn } from "@/lib/utils";

import {
  type Range,
  addDays,
  addMonths,
  clampWeek,
  defaultWeek,
  formatDate,
  formatDay,
  formatLongDay,
  formatMonth,
  formatWeek,
  type Holiday,
  holidayOn,
  inRange,
  isoDay,
  mondayOf,
  monthGrid,
  monthOf,
  parseDay,
  sameDay,
  semesterRange,
  weekDays,
  weekdayName,
} from "./calendar";
import { type Lesson, SLOTS, loadWeek, useStudentData } from "./data";
import { NotReady, PageTitle } from "./states";

function LessonCard({ lesson }: { lesson: Lesson }) {
  return (
    <div className="grid gap-0.5 rounded-md border-l-4 border-primary bg-secondary p-2 text-secondary-foreground">
      <span className="font-medium leading-tight">{lesson.subject.name}</span>
      <span className="text-xs">
        {lesson.subject.code} · {lesson.room}
      </span>
      <span className="text-xs">{lesson.teacher}</span>
    </div>
  );
}

/** The lessons of one calendar day: its weekday's classes, only inside the semester and not on a
 * holiday (decision 052). */
function lessonsOn(day: Date, lessons: Lesson[], range: Range, holidays: Holiday[]): Lesson[] {
  if (!inRange(day, range) || holidayOn(day, holidays)) return [];
  const name = weekdayName(day);
  return lessons.filter((l) => l.weekday === name);
}

function Toolbar({
  title,
  onPrevious,
  onToday,
  onNext,
  todayLabel,
  canPrevious,
  canNext,
  view,
  onView,
}: {
  title: string;
  onPrevious: () => void;
  onToday: () => void;
  onNext: () => void;
  todayLabel: string;
  canPrevious: boolean;
  canNext: boolean;
  view: "week" | "month";
  onView: (view: "week" | "month") => void;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={onPrevious} disabled={!canPrevious}>
          ‹ Previous
        </Button>
        <Button variant="outline" size="sm" onClick={onToday}>
          {todayLabel}
        </Button>
        <Button variant="outline" size="sm" onClick={onNext} disabled={!canNext}>
          Next ›
        </Button>
        <h2 className="ml-2 text-lg font-semibold" aria-live="polite">
          {title}
        </h2>
      </div>
      <div role="group" aria-label="View" className="inline-flex rounded-md border bg-card p-0.5">
        {(["week", "month"] as const).map((option) => (
          <Button
            key={option}
            variant={view === option ? "secondary" : "ghost"}
            size="sm"
            aria-pressed={view === option}
            onClick={() => onView(option)}
          >
            {option === "week" ? "Week" : "Month"}
          </Button>
        ))}
      </div>
    </div>
  );
}

function WeekView({
  monday,
  lessons,
  range,
  holidays,
  today,
}: {
  monday: Date;
  lessons: Lesson[];
  range: Range;
  holidays: Holiday[];
  today: Date;
}) {
  const days = weekDays(monday);
  const slots = [...SLOTS];
  for (const l of lessons) {
    if (!slots.some(([start, end]) => start === l.start && end === l.end)) {
      slots.push([l.start, l.end]);
    }
  }
  slots.sort(([a], [b]) => a.localeCompare(b));
  if (!days.some((d) => inRange(d, range))) {
    return <p className="text-muted-foreground">No classes this week.</p>;
  }
  return (
    <>
      <table className="hidden w-full table-fixed border-separate border-spacing-2 md:table">
        <thead>
          <tr>
            <th className="w-28 text-left text-sm font-medium text-muted-foreground">Time</th>
            {days.map((day) => (
              <th
                key={isoDay(day)}
                aria-current={sameDay(day, today) ? "date" : undefined}
                className={cn(
                  "rounded-md px-2 py-1 text-left text-sm font-medium text-muted-foreground",
                  sameDay(day, today) && "bg-accent text-accent-foreground",
                )}
              >
                {formatDay(day)}
                {holidayOn(day, holidays) && (
                  <span className="block text-xs font-normal" data-demo="holiday">
                    Holiday: {holidayOn(day, holidays)}
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {slots.map(([start, end]) => (
            <tr key={start}>
              <td className="align-top text-sm text-muted-foreground">
                {start}–{end}
              </td>
              {days.map((day) => (
                <td
                  key={isoDay(day)}
                  className={cn(
                    "h-24 rounded-md align-top",
                    (!inRange(day, range) || holidayOn(day, holidays)) && "bg-muted",
                    sameDay(day, today) && "bg-accent/40",
                  )}
                >
                  <div className="grid gap-2">
                    {lessonsOn(day, lessons, range, holidays)
                      .filter((l) => l.start === start)
                      .map((lesson) => (
                        <LessonCard key={lesson.courseId + start} lesson={lesson} />
                      ))}
                  </div>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="grid gap-6 md:hidden">
        {days.map((day) => {
          const own = lessonsOn(day, lessons, range, holidays);
          const holiday = holidayOn(day, holidays);
          return (
            <section key={isoDay(day)} className="grid gap-2">
              <h3 className={cn("font-semibold", sameDay(day, today) && "text-primary")}>
                {formatLongDay(day)}
              </h3>
              {own.length === 0 && (
                <p className="text-sm text-muted-foreground">
                  {holiday ? `Holiday: ${holiday}` : "Free"}
                </p>
              )}
              {own.map((lesson) => (
                <div
                  key={lesson.courseId + lesson.start}
                  className="grid grid-cols-[6rem_1fr] gap-2"
                >
                  <span className="text-sm text-muted-foreground">
                    {lesson.start}–{lesson.end}
                  </span>
                  <LessonCard lesson={lesson} />
                </div>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}

const WEEKDAY_HEADERS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function MonthView({
  month,
  lessons,
  range,
  holidays,
  today,
  onOpenWeek,
}: {
  month: Date;
  lessons: Lesson[];
  range: Range;
  holidays: Holiday[];
  today: Date;
  onOpenWeek: (day: Date) => void;
}) {
  const rows = monthGrid(month);
  const daysWithClasses = rows
    .flat()
    .filter(
      (d) => d.getMonth() === month.getMonth() && lessonsOn(d, lessons, range, holidays).length > 0,
    );
  return (
    <>
      <table className="hidden w-full table-fixed border-separate border-spacing-1 md:table">
        <thead>
          <tr>
            {WEEKDAY_HEADERS.map((name) => (
              <th key={name} className="text-left text-sm font-medium text-muted-foreground">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((week) => (
            <tr key={isoDay(week[0])}>
              {week.map((day) => {
                const own = lessonsOn(day, lessons, range, holidays);
                const holiday = holidayOn(day, holidays);
                const outside = day.getMonth() !== month.getMonth() || !inRange(day, range);
                return (
                  <td key={isoDay(day)} className="h-28 align-top">
                    <button
                      type="button"
                      onClick={() => onOpenWeek(day)}
                      aria-label={`Open the week of ${formatLongDay(day)}`}
                      className={cn(
                        "grid h-full w-full content-start gap-1 rounded-md border bg-card p-1.5 text-left hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
                        outside && "bg-muted text-muted-foreground",
                        sameDay(day, today) && "border-primary",
                      )}
                    >
                      <span
                        className={cn("text-xs font-medium", sameDay(day, today) && "text-primary")}
                      >
                        {day.getDate()}
                      </span>
                      {holiday && <span className="truncate text-xs">Holiday: {holiday}</span>}
                      {own.map((l) => (
                        <span key={l.courseId + l.start} className="truncate text-xs">
                          <span className="text-muted-foreground">{l.start}</span> {l.subject.name}
                        </span>
                      ))}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="grid gap-4 md:hidden">
        {daysWithClasses.length === 0 && (
          <p className="text-muted-foreground">No classes this month.</p>
        )}
        {daysWithClasses.map((day) => (
          <section key={isoDay(day)} className="grid gap-1">
            <button
              type="button"
              className="text-left font-semibold hover:underline"
              onClick={() => onOpenWeek(day)}
            >
              {formatLongDay(day)}
            </button>
            {lessonsOn(day, lessons, range, holidays).map((l) => (
              <p key={l.courseId + l.start} className="text-sm">
                <span className="text-muted-foreground">{l.start}</span> {l.subject.name} · {l.room}
              </p>
            ))}
          </section>
        ))}
      </div>
    </>
  );
}

/** Weeks with dates and a month calendar, inside the semester (decision 035). The view and the
 * week or month are in the URL: ?week=2026-11-09, ?view=month&month=2026-11. */
export default function Timetable(props: PageProps) {
  const [result, retry] = useStudentData(props, (id) => loadWeek(props.session, id));
  const [params, setParams] = useSearchParams();
  if (result.state !== "ready") {
    return (
      <>
        <PageTitle title="Timetable" />
        <NotReady result={result} what="Timetable" retry={retry} />
      </>
    );
  }
  const { overview, lessons, holidays } = result.data;
  const heading = (
    <PageTitle title="Timetable">
      {overview.semester?.name ?? "No semester"} · {overview.programme.name}, semester{" "}
      {overview.semester_number}
    </PageTitle>
  );
  if (overview.semester === null || lessons.length === 0) {
    return (
      <>
        {heading}
        <p className="text-muted-foreground">No classes this semester.</p>
      </>
    );
  }
  const range = semesterRange(overview.semester);
  const today = new Date();
  const fallback = defaultWeek(today, range);
  const weekParam = params.get("week");
  const monday = clampWeek(weekParam ? mondayOf(parseDay(weekParam)) : fallback, range);
  const firstMonth = monthOf(range.start);
  const lastMonth = monthOf(range.end);
  const monthParam = params.get("month");
  let month = monthParam ? monthOf(parseDay(`${monthParam}-01`)) : monthOf(monday);
  month = month < firstMonth ? firstMonth : month > lastMonth ? lastMonth : month;
  const view = params.get("view") === "month" ? "month" : "week";
  const semesterLine = `Semester runs ${formatDate(range.start)} – ${formatDate(range.end)}`;

  const showWeek = (day: Date) => setParams({ week: isoDay(mondayOf(day)) });
  const showMonth = (first: Date) => setParams({ view: "month", month: isoDay(first).slice(0, 7) });

  return (
    <>
      {heading}
      {view === "week" ? (
        <Toolbar
          view="week"
          onView={(v) => (v === "month" ? showMonth(monthOf(monday)) : showWeek(monday))}
          title={`Week of ${formatWeek(monday)}`}
          todayLabel="This week"
          onToday={() => setParams({})}
          onPrevious={() => showWeek(addDays(monday, -7))}
          onNext={() => showWeek(addDays(monday, 7))}
          canPrevious={monday > mondayOf(range.start)}
          canNext={monday < mondayOf(range.end)}
        />
      ) : (
        <Toolbar
          view="month"
          onView={(v) =>
            // back to the shown week if it is in this month, else the month's first week
            v === "week"
              ? showWeek(monday.getMonth() === month.getMonth() ? monday : month)
              : undefined
          }
          title={formatMonth(month)}
          todayLabel="This month"
          onToday={() => showMonth(monthOf(fallback))}
          onPrevious={() => showMonth(addMonths(month, -1))}
          onNext={() => showMonth(addMonths(month, 1))}
          canPrevious={month > firstMonth}
          canNext={month < lastMonth}
        />
      )}
      <p className="mb-4 text-sm text-muted-foreground">{semesterLine}</p>
      {view === "week" ? (
        <WeekView
          monday={monday}
          lessons={lessons}
          range={range}
          holidays={holidays}
          today={today}
        />
      ) : (
        <MonthView
          month={month}
          lessons={lessons}
          range={range}
          holidays={holidays}
          today={today}
          onOpenWeek={showWeek}
        />
      )}
    </>
  );
}
