// A fake gateway for the student pages: auth-service plus the reads of decision 035.
import { vi } from "vitest";

import { json, pair, problem } from "../helpers";

export const STUDENT = "student-1";

export const OVERVIEW = {
  student_id: STUDENT,
  semester_number: 1,
  programme: {
    id: "p-bcs",
    code: "BCS",
    name: "Computer Science",
    degree: "bachelor",
    semesters: 6,
    ects_total: 180,
  },
  semester: {
    id: "sem-w",
    name: "Winter 2026/27",
    start_date: "2026-10-01",
    end_date: "2027-01-31",
  },
  courses: [
    {
      id: "c-db",
      teacher_id: "t-dinu",
      subject: { id: "s-db", code: "BCS-1-03", name: "Databases", ects: 5, semester_number: 1 },
    },
    {
      id: "c-prog",
      teacher_id: "t-popa",
      subject: {
        id: "s-prog",
        code: "BCS-1-01",
        name: "Programming 1",
        ects: 5,
        semester_number: 1,
      },
    },
  ],
};

const CLASSES = [
  { course_id: "c-db", room_id: "r1", weekday: "monday", start_time: "08:00", end_time: "11:00" },
  { course_id: "c-db", room_id: "r2", weekday: "thursday", start_time: "11:30", end_time: "14:30" },
  {
    course_id: "c-prog",
    room_id: "r1",
    weekday: "tuesday",
    start_time: "15:00",
    end_time: "18:00",
  },
];

const SUBJECTS = [
  OVERVIEW.courses[0].subject,
  OVERVIEW.courses[1].subject,
  { id: "s-alg", code: "BCS-2-01", name: "Algorithms 1", ects: 5, semester_number: 2 },
];

const page = (items: unknown[]) => json(200, { items, total: items.length, limit: 50, offset: 0 });

export type Answer = (url: string, init?: RequestInit) => Response | undefined;

/** Stubs fetch. `override` answers first (return undefined to fall through). Returns the URLs. */
export function fakeGateway(override: Answer = () => undefined): string[] {
  const urls: string[] = [];
  localStorage.setItem("student-ui.refresh_token", "refresh-old"); // keepLogin "device" (040)
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    urls.push(url);
    const special = override(url, init);
    if (special) return special;
    const path = url.split("?")[0];
    if (path === "/api/auth/refresh") return json(200, pair("student"));
    if (path === "/api/auth/me")
      return json(200, {
        id: "u1",
        email: "ioana@example.com",
        role: "student",
        person_id: STUDENT,
      });
    if (path === `/api/curriculum/students/${STUDENT}/overview`) return json(200, OVERVIEW);
    if (path === "/api/schedule/classes") return page(CLASSES);
    if (path === "/api/schedule/rooms")
      return page([
        { id: "r1", name: "S101" },
        { id: "r2", name: "S102" },
      ]);
    if (path === "/api/schedule/holidays") return page([]); // decision 052; tests override it
    if (path === "/api/people/teachers")
      return page([
        { id: "t-dinu", name: "Dr. Tudor Dinu" },
        { id: "t-popa", name: "Dr. Ana Popa" },
      ]);
    if (path === "/api/curriculum/subjects") return page(SUBJECTS);
    if (path === `/api/people/students/${STUDENT}`)
      return json(200, { name: "Ioana Moldovan", email: "ioana@example.com", group: "A1" });
    return problem(404, "not_found");
  });
  return urls;
}
