// Data of the attendance page (decision 039): the teacher's classes, and one check-in session.
// Everything goes through the gateway as the logged-in teacher.
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

interface Page<T> {
  items: T[];
  total: number;
}

interface ClassRow {
  id: string;
  course_id: string;
  room_id: string;
  weekday: string;
  start_time: string;
  end_time: string;
}

export interface MyClass {
  id: string;
  subject: string; // "BCS-1-03 Databases"
  weekday: string;
  start: string;
  end: string;
  room: string;
  openSession: string | null; // id of the open check-in session, if any
}

/** A check-in session of attendance-service (decision 038). */
export interface CheckInSession {
  id: string;
  class_id: string;
  opened_at: string;
  closes_at: string;
  closed_at: string | null;
  roster_size: number;
  check_in_count: number;
}

export interface Code {
  code: string;
  expires_in: number; // seconds until the code changes
}

/** How often the screen refreshes; tests make the clock faster. */
export const TIMING = { secondMs: 1000, countsMs: 5000 };

const WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export const dayName = (weekday: string) => weekday.charAt(0).toUpperCase() + weekday.slice(1);

/** The teacher's weekly classes with subject and room, and which ones have an open session. */
export async function loadClasses(api: Api, teacherId: string): Promise<MyClass[]> {
  const me = encodeURIComponent(teacherId);
  const [classes, courses, rooms, open] = await Promise.all([
    api.getJson<Page<ClassRow>>(`/api/schedule/classes?teacher_id=${me}&limit=200`),
    api.getJson<Page<{ id: string; subject_id: string }>>(
      `/api/curriculum/courses?teacher_id=${me}&limit=200`,
    ),
    api.getJson<Page<{ id: string; name: string }>>("/api/schedule/rooms?limit=200"),
    api.getJson<Page<CheckInSession>>("/api/attendance/sessions?open=true&limit=200"),
  ]);
  const subjectIds = [...new Set(courses.items.map((c) => c.subject_id))];
  const subjects = await Promise.all(
    subjectIds.map((id) =>
      api.getJson<{ id: string; code: string; name: string }>(`/api/curriculum/subjects/${id}`),
    ),
  );
  const subjectName = new Map(subjects.map((s) => [s.id, `${s.code} ${s.name}`]));
  const subjectOf = new Map(courses.items.map((c) => [c.id, subjectName.get(c.subject_id)]));
  const roomName = new Map(rooms.items.map((r) => [r.id, r.name]));
  const openOf = new Map(open.items.map((s) => [s.class_id, s.id]));
  return classes.items
    .map((row) => ({
      id: row.id,
      subject: subjectOf.get(row.course_id) ?? "Unknown course",
      weekday: row.weekday,
      start: row.start_time,
      end: row.end_time,
      room: roomName.get(row.room_id) ?? "Unknown room",
      openSession: openOf.get(row.id) ?? null,
    }))
    .sort(
      (a, b) => WEEK.indexOf(a.weekday) - WEEK.indexOf(b.weekday) || a.start.localeCompare(b.start),
    );
}

/** The open session of a class (after `409 session_already_open`). */
export async function openSessionOf(api: Api, classId: string): Promise<string | null> {
  const open = await api.getJson<Page<CheckInSession>>(
    `/api/attendance/sessions?open=true&class_id=${encodeURIComponent(classId)}`,
  );
  return open.items[0]?.id ?? null;
}

export function startSession(api: Api, classId: string): Promise<CheckInSession> {
  return api.postJson("/api/attendance/sessions", { class_id: classId });
}

export function readSession(api: Api, id: string): Promise<CheckInSession> {
  return api.getJson(`/api/attendance/sessions/${encodeURIComponent(id)}`);
}

export function readCode(api: Api, id: string): Promise<Code> {
  return api.getJson(`/api/attendance/sessions/${encodeURIComponent(id)}/code`);
}

export function closeSession(api: Api, id: string): Promise<CheckInSession> {
  return api.postJson(`/api/attendance/sessions/${encodeURIComponent(id)}/close`, {});
}

export interface CheckInRow {
  student_id: string;
  checked_at: string;
}

const PAGE = 200; // the largest page attendance-service gives (decision 017)
const IDS_PER_CALL = 50; // people-service accepts at most 50 ids (decision 041)

/** Every page of a list of attendance-service. */
async function all<T>(api: Api, path: string): Promise<T[]> {
  const items: T[] = [];
  for (let offset = 0; ; offset += PAGE) {
    const page = await api.getJson<Page<T>>(`${path}?limit=${PAGE}&offset=${offset}`);
    items.push(...page.items);
    if (page.items.length === 0 || offset + PAGE >= page.total) return items;
  }
}

/** The students copied when the session opened (decision 041). */
export async function readRoster(api: Api, id: string): Promise<string[]> {
  const rows = await all<{ student_id: string }>(
    api,
    `/api/attendance/sessions/${encodeURIComponent(id)}/roster`,
  );
  return rows.map((row) => row.student_id);
}

/** Who checked in to the session, and when. */
export function readCheckIns(api: Api, id: string): Promise<CheckInRow[]> {
  return all<CheckInRow>(api, `/api/attendance/sessions/${encodeURIComponent(id)}/check-ins`);
}

/** Names of students by id, 50 ids per call to people-service. */
export async function readNames(api: Api, ids: string[]): Promise<Map<string, string>> {
  const chunks: string[][] = [];
  for (let i = 0; i < ids.length; i += IDS_PER_CALL) chunks.push(ids.slice(i, i + IDS_PER_CALL));
  const pages = await Promise.all(
    chunks.map((chunk) =>
      api.getJson<Page<{ id: string; name: string }>>(
        `/api/people/students?${chunk.map((id) => `id=${encodeURIComponent(id)}`).join("&")}&limit=${IDS_PER_CALL}`,
      ),
    ),
  );
  return new Map(pages.flatMap((page) => page.items.map((s) => [s.id, s.name] as const)));
}

/** The link the QR holds (decision 040): the student portal's check-in page with the code. The
 * student host is this page's host with `teacher.` replaced by `student.` (same port), so it works
 * on teacher.localhost:8443 and in phone test mode (teacher.<ip>.sslip.io:9443) without a setting. */
export function checkInLink(
  code: string,
  page: Pick<Location, "protocol" | "host"> = window.location,
): string {
  const host = page.host.replace(/^teacher\./, "student.");
  return `${page.protocol}//${host}/check-in?code=${encodeURIComponent(code)}`;
}

/** Closed by the teacher, or its 15 minutes are over. */
export const isClosed = (s: CheckInSession, now = Date.now()) =>
  s.closed_at !== null || Date.parse(s.closes_at) <= now;
