// Dates for the timetable (decision 035): every class repeats weekly between the semester's
// start and end date. Dates are local calendar days ("2026-11-09"), never times or time zones.

export const WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday"] as const;

/** "2026-11-09" -> a Date at local midnight. */
export function parseDay(value: string): Date {
  const [y, m, d] = value.split("-").map(Number);
  return new Date(y, m - 1, d);
}

/** A Date -> "2026-11-09" (local calendar day). */
export function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

/** The Monday of the week of `date`. */
export function mondayOf(date: Date): Date {
  return addDays(date, -((date.getDay() + 6) % 7));
}

/** Monday to Friday of the week that starts on `monday`. */
export function weekDays(monday: Date): Date[] {
  return WEEKDAY_NAMES.map((_, i) => addDays(monday, i));
}

/** "monday" … "sunday" for a date. */
export function weekdayName(date: Date): string {
  return ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"][
    date.getDay()
  ];
}

export function sameDay(a: Date, b: Date): boolean {
  return isoDay(a) === isoDay(b);
}

export interface Range {
  start: Date;
  end: Date;
}

export function semesterRange(semester: { start_date: string; end_date: string }): Range {
  return { start: parseDay(semester.start_date), end: parseDay(semester.end_date) };
}

export function inRange(date: Date, range: Range): boolean {
  return date >= range.start && date <= range.end;
}

/** The week to open: this week while it touches the semester, otherwise the first week. */
export function defaultWeek(today: Date, range: Range): Date {
  const monday = mondayOf(today);
  const touches = addDays(monday, 6) >= range.start && monday <= range.end;
  return touches ? monday : mondayOf(range.start);
}

/** Keeps `monday` between the first and the last week of the semester. */
export function clampWeek(monday: Date, range: Range): Date {
  const first = mondayOf(range.start);
  const last = mondayOf(range.end);
  return monday < first ? first : monday > last ? last : monday;
}

/** First day of the month of `date`. */
export function monthOf(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

export function addMonths(month: Date, n: number): Date {
  return new Date(month.getFullYear(), month.getMonth() + n, 1);
}

/** The Mon–Sun rows of a month view: whole weeks covering the month. */
export function monthGrid(month: Date): Date[][] {
  const last = new Date(month.getFullYear(), month.getMonth() + 1, 0);
  const rows: Date[][] = [];
  for (let monday = mondayOf(month); monday <= last; monday = addDays(monday, 7)) {
    rows.push(Array.from({ length: 7 }, (_, i) => addDays(monday, i)));
  }
  return rows;
}

const fmt = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-GB", options);
export const formatDay = (d: Date) =>
  fmt({ weekday: "short", day: "numeric", month: "short" }).format(d); // Mon 9 Nov
export const formatLongDay = (d: Date) =>
  fmt({ weekday: "long", day: "numeric", month: "long" }).format(d); // Monday 9 November
export const formatDate = (d: Date) =>
  fmt({ day: "numeric", month: "short", year: "numeric" }).format(d); // 9 Nov 2026
export const formatMonth = (d: Date) => fmt({ month: "long", year: "numeric" }).format(d); // November 2026

/** "9 – 13 Nov 2026" (or "30 Nov – 4 Dec 2026"). */
export function formatWeek(monday: Date): string {
  const friday = addDays(monday, 4);
  const start =
    monday.getMonth() === friday.getMonth()
      ? String(monday.getDate())
      : fmt({ day: "numeric", month: "short" }).format(monday);
  return `${start} – ${formatDate(friday)}`;
}

/** Days without classes, set by the admin (decision 052). Dates are "2026-12-21" (local days). */
export interface Holiday {
  name: string;
  start_date: string;
  end_date: string;
}

/** The name of a holiday that covers `day`, or null. */
export function holidayOn(day: Date, holidays: Holiday[]): string | null {
  const iso = isoDay(day);
  return holidays.find((h) => h.start_date <= iso && iso <= h.end_date)?.name ?? null;
}
