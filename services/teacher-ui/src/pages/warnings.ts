// Data of the warnings page (decision 042): the AI scan's warnings for the teacher's own courses,
// with course and student names. Everything goes through the gateway as the logged-in teacher.
import type { PageProps } from "../lib/pages";
import { readNames } from "./attendance";

type Api = PageProps["session"];

interface Page<T> {
  items: T[];
  total: number;
}

/** The figures anomaly-service stores with a warning (numbers only). */
export interface Figures {
  sessions: number;
  rate: number;
  class_rate: number;
  recent_rate: number | null;
  streak: number;
  late: number;
}

interface WarningRow {
  id: string;
  student_id: string;
  course_id: string;
  score: number;
  features: Figures;
  reason: string;
  reason_source: "llm" | "template";
  created_at: string;
}

export interface Warning {
  id: string;
  student: string;
  course: string;
  reason: string;
  byLlm: boolean;
  figures: Figures;
}

export interface Warnings {
  scannedAt: string | null; // when the latest scan stored them
  items: Warning[];
}

/** Warnings of the latest scan, strangest first (the order anomaly-service gives). Names are a
 * nice-to-have: if people-service does not answer, the list still shows. */
export async function loadWarnings(api: Api, teacherId: string): Promise<Warnings> {
  const me = encodeURIComponent(teacherId);
  const [warnings, courses] = await Promise.all([
    api.getJson<Page<WarningRow>>("/api/anomaly/warnings?limit=200"),
    api.getJson<Page<{ id: string; subject_id: string }>>(
      `/api/curriculum/courses?teacher_id=${me}&limit=200`,
    ),
  ]);
  if (warnings.items.length === 0) return { scannedAt: null, items: [] };
  const subjectIds = [...new Set(courses.items.map((c) => c.subject_id))];
  const [subjects, names] = await Promise.all([
    Promise.all(
      subjectIds.map((id) =>
        api.getJson<{ id: string; code: string; name: string }>(`/api/curriculum/subjects/${id}`),
      ),
    ),
    readNames(api, [...new Set(warnings.items.map((w) => w.student_id))]).catch(
      () => new Map<string, string>(),
    ),
  ]);
  const subjectName = new Map(subjects.map((s) => [s.id, `${s.code} ${s.name}`]));
  const courseName = new Map(courses.items.map((c) => [c.id, subjectName.get(c.subject_id)]));
  return {
    scannedAt: warnings.items[0].created_at,
    items: warnings.items.map((w) => ({
      id: w.id,
      student: names.get(w.student_id) ?? "Name not available",
      course: courseName.get(w.course_id) ?? "Unknown course",
      reason: w.reason,
      byLlm: w.reason_source === "llm",
      figures: w.features,
    })),
  };
}

export const percent = (share: number | null) =>
  share === null ? "–" : `${Math.round(share * 100)}%`;
