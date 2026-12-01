// Data of the classes page (UC12): the teacher's own courses and the rooms to choose from, and
// the call that adds a weekly class. schedule-service takes the teacher and the semester from the
// course (decision 032) and refuses a room or teacher that is busy at that time.
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

interface Page<T> {
  items: T[];
  total: number;
}

export const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;
export type Weekday = (typeof WEEKDAYS)[number];

export interface Option {
  id: string;
  label: string;
}

export interface Choices {
  courses: Option[]; // "BCS-1-03 Databases"
  rooms: Option[]; // "A-101 (Main building, 30 seats)"
}

export interface NewClass {
  course_id: string;
  room_id: string;
  weekday: Weekday;
  start_time: string; // "HH:MM"
  end_time: string;
}

/** The teacher's courses with subject names, and every room, sorted for the form. */
export async function loadChoices(api: Api, teacherId: string): Promise<Choices> {
  const me = encodeURIComponent(teacherId);
  const [courses, rooms] = await Promise.all([
    api.getJson<Page<{ id: string; subject_id: string }>>(
      `/api/curriculum/courses?teacher_id=${me}&limit=200`,
    ),
    api.getJson<Page<{ id: string; name: string; building: string; capacity: number }>>(
      "/api/schedule/rooms?limit=200",
    ),
  ]);
  const subjectIds = [...new Set(courses.items.map((c) => c.subject_id))];
  const subjects = await Promise.all(
    subjectIds.map((id) =>
      api.getJson<{ id: string; code: string; name: string }>(`/api/curriculum/subjects/${id}`),
    ),
  );
  const subjectName = new Map(subjects.map((s) => [s.id, `${s.code} ${s.name}`]));
  const byLabel = (a: Option, b: Option) => a.label.localeCompare(b.label);
  return {
    courses: courses.items
      .map((c) => ({ id: c.id, label: subjectName.get(c.subject_id) ?? "Unknown course" }))
      .sort(byLabel),
    rooms: rooms.items
      .map((r) => ({ id: r.id, label: `${r.name} (${r.building}, ${r.capacity} seats)` }))
      .sort(byLabel),
  };
}

/** POST /api/schedule/classes. A 409 (room or teacher busy) comes back as an ApiError. */
export function createClass(api: Api, body: NewClass): Promise<{ id: string }> {
  return api.postJson("/api/schedule/classes", body);
}
