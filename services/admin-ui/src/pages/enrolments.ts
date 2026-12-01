// Data of the Enrolments page (UC13): students from people-service, a student's study from
// curriculum-service, and the call that enrols them in a course. curriculum-service checks the
// rule itself (decision 031): the course is in the student's programme and semester number.
import { ApiError } from "../auth/api";
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

interface Page<T> {
  items: T[];
  total: number;
}

const PAGE = 200; // the largest page the portal services give (decision 017)

export interface Student {
  id: string;
  name: string;
  email: string;
  group: string;
}

export interface Option {
  id: string;
  label: string; // "BCS-1-03 Databases"
}

export interface Study {
  programme: string; // "BCS Computer Science"
  semesterNumber: number;
  semester: string | null; // "Winter 2026/27", null while no semester exists
  enrolled: Option[]; // the student's courses in the current semester
  open: Option[]; // courses of the programme and semester number not taken yet
}

/** Every student, by name. */
export async function loadStudents(api: Api): Promise<Student[]> {
  const students: Student[] = [];
  for (let offset = 0; ; offset += PAGE) {
    const page = await api.getJson<Page<Student>>(
      `/api/people/students?limit=${PAGE}&offset=${offset}`,
    );
    students.push(...page.items);
    if (page.items.length === 0 || offset + PAGE >= page.total) break;
  }
  return students.sort((a, b) => a.name.localeCompare(b.name));
}

interface Overview {
  semester_number: number;
  programme: { id: string; code: string; name: string };
  semester: { id: string; name: string } | null;
  courses: { id: string; subject: { code: string; name: string } }[];
}

/** The student's programme, semester and courses; null when they are in no programme yet. */
export async function loadStudy(api: Api, studentId: string): Promise<Study | null> {
  let overview: Overview;
  try {
    overview = await api.getJson<Overview>(
      `/api/curriculum/students/${encodeURIComponent(studentId)}/overview`,
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
  const label = (s: { code: string; name: string }) => `${s.code} ${s.name}`;
  const enrolled = overview.courses.map((c) => ({ id: c.id, label: label(c.subject) }));
  let open: Option[] = [];
  if (overview.semester) {
    const query = `programme_id=${overview.programme.id}&semester_number=${overview.semester_number}`;
    const [subjects, courses] = await Promise.all([
      api.getJson<Page<{ id: string; code: string; name: string }>>(
        `/api/curriculum/subjects?${query}&limit=${PAGE}`,
      ),
      api.getJson<Page<{ id: string; subject_id: string }>>(
        `/api/curriculum/courses?semester_id=${overview.semester.id}&limit=${PAGE}`,
      ),
    ]);
    const subjectOf = new Map(subjects.items.map((s) => [s.id, label(s)]));
    const taken = new Set(enrolled.map((c) => c.id));
    open = courses.items
      .filter((c) => subjectOf.has(c.subject_id) && !taken.has(c.id))
      .map((c) => ({ id: c.id, label: subjectOf.get(c.subject_id)! }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }
  return {
    programme: `${overview.programme.code} ${overview.programme.name}`,
    semesterNumber: overview.semester_number,
    semester: overview.semester?.name ?? null,
    enrolled,
    open,
  };
}

/** POST /api/curriculum/course-enrolments (admin only). A 409 or 422 comes back as an ApiError. */
export function enrol(api: Api, studentId: string, courseId: string): Promise<{ id: string }> {
  return api.postJson("/api/curriculum/course-enrolments", {
    student_id: studentId,
    course_id: courseId,
  });
}
