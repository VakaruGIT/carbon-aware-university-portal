// Data of the student pages (decision 035): one combined read per owning service, about 5 calls,
// all through the gateway as the logged-in student.
import type { Holiday } from "./calendar";
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../auth/api";
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

export interface Subject {
  id: string;
  code: string;
  name: string;
  ects: number;
  semester_number: number;
}

export interface Overview {
  student_id: string;
  semester_number: number;
  programme: {
    id: string;
    code: string;
    name: string;
    degree: string;
    semesters: number;
    ects_total: number;
  };
  semester: { id: string; name: string; start_date: string; end_date: string } | null;
  courses: { id: string; teacher_id: string; subject: Subject }[];
}

interface ClassRow {
  course_id: string;
  room_id: string;
  weekday: string;
  start_time: string;
  end_time: string;
}

interface Page<T> {
  items: T[];
  total: number;
}

export interface Lesson {
  courseId: string;
  weekday: string;
  start: string;
  end: string;
  subject: Subject;
  room: string;
  teacher: string;
}

export interface Week {
  overview: Overview;
  lessons: Lesson[];
  holidays: Holiday[]; // decision 052
  teacherOf: Record<string, string>; // course id -> teacher name
}

export const WEEKDAYS = [
  ["monday", "Mon", "Monday"],
  ["tuesday", "Tue", "Tuesday"],
  ["wednesday", "Wed", "Wednesday"],
  ["thursday", "Thu", "Thursday"],
  ["friday", "Fri", "Friday"],
] as const;

/** The three daily 180-minute slots (decision 032); other times found in the data are added. */
export const SLOTS: [string, string][] = [
  ["08:00", "11:00"],
  ["11:30", "14:30"],
  ["15:00", "18:00"],
];

const ids = (name: string, values: string[]) =>
  values.map((v) => `${name}=${encodeURIComponent(v)}`).join("&");

export function overview(api: Api, studentId: string): Promise<Overview> {
  return api.getJson(`/api/curriculum/students/${studentId}/overview`);
}

/** The student's week: overview, then classes, rooms and teachers in parallel. */
export async function loadWeek(api: Api, studentId: string): Promise<Week> {
  const data = await overview(api, studentId);
  const courseIds = data.courses.map((c) => c.id);
  if (courseIds.length === 0) {
    return { overview: data, lessons: [], teacherOf: {}, holidays: [] };
  }
  const teacherIds = [...new Set(data.courses.map((c) => c.teacher_id))];
  const [classes, rooms, teachers, holidays] = await Promise.all([
    api.getJson<Page<ClassRow>>(`/api/schedule/classes?${ids("course_id", courseIds)}&limit=200`),
    api.getJson<Page<{ id: string; name: string }>>("/api/schedule/rooms?limit=200"),
    api.getJson<Page<{ id: string; name: string }>>(
      `/api/people/teachers?${ids("id", teacherIds)}&limit=50`,
    ),
    api.getJson<Page<Holiday>>("/api/schedule/holidays?limit=200"),
  ]);
  const roomName = new Map(rooms.items.map((r) => [r.id, r.name]));
  const teacherName = new Map(teachers.items.map((t) => [t.id, t.name]));
  const course = new Map(data.courses.map((c) => [c.id, c]));
  const teacherOf = Object.fromEntries(
    data.courses.map((c) => [c.id, teacherName.get(c.teacher_id) ?? "Unknown teacher"]),
  );
  const lessons = classes.items
    .filter((row) => course.has(row.course_id))
    .map((row) => ({
      courseId: row.course_id,
      weekday: row.weekday,
      start: row.start_time,
      end: row.end_time,
      subject: course.get(row.course_id)!.subject,
      room: roomName.get(row.room_id) ?? "Unknown room",
      teacher: teacherOf[row.course_id],
    }))
    .sort((a, b) => dayIndex(a.weekday) - dayIndex(b.weekday) || a.start.localeCompare(b.start));
  return { overview: data, lessons, teacherOf, holidays: holidays.items };
}

export function dayIndex(weekday: string): number {
  const i = WEEKDAYS.findIndex(([day]) => day === weekday);
  return i === -1 ? WEEKDAYS.length : i;
}

export function shortDay(weekday: string): string {
  return WEEKDAYS.find(([day]) => day === weekday)?.[1] ?? weekday;
}

export type Loaded<T> =
  | { state: "loading" }
  | { state: "ready"; data: T }
  | { state: "no-programme" } // no programme enrolment yet (overview 404)
  | { state: "not-linked" } // the login has no student record
  | { state: "error" };

/** Loads `load(studentId)` and offers `retry`. 404 of the overview means no programme yet. */
export function useStudentData<T>(
  { user }: PageProps,
  load: (studentId: string) => Promise<T>,
): [Loaded<T>, () => void] {
  const [result, setResult] = useState<Loaded<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const studentId = user.person_id;
  // Pages pass a new function on every render; the first one is kept, so it loads once.
  const run = useCallback(load, []);

  useEffect(() => {
    if (studentId === null) {
      setResult({ state: "not-linked" });
      return;
    }
    let cancelled = false;
    setResult({ state: "loading" });
    run(studentId)
      .then((data) => !cancelled && setResult({ state: "ready", data }))
      .catch((error: unknown) => {
        if (cancelled) return;
        // Only curriculum-service's own answer means "no programme"; a 404 of the gateway
        // (route not public) is an error like any other.
        const missing =
          error instanceof ApiError && error.status === 404 && error.type === "not_found";
        setResult({ state: missing ? "no-programme" : "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [studentId, run, attempt]);

  return [result, () => setAttempt((n) => n + 1)];
}
