// Steps of Enter demo in the admin portal (README -> Demo mode). Per UI, like the pages.
import type { DemoStep } from "@/lib/demo";

export const DEMO: DemoStep[] = [
  {
    path: "/users",
    target: "main table",
    title: "Every login",
    text: "All logins of the portal, with their role. Filter by role above.",
  },
  {
    path: "/users",
    target: '[data-demo="create"]',
    title: "Create a login",
    text: "Only the admin host can do this: the other portals cannot reach it.",
  },
  {
    path: "/people",
    target: '[data-demo="people"]',
    title: "Students and teachers",
    text: "The admin adds, changes and deletes them; teachers and students cannot.",
  },
  {
    path: "/enrolments",
    target: '[data-demo="student"]',
    title: "Enrol a student",
    text: "Pick a student: only open courses of their programme and semester are offered.",
  },
  {
    path: "/holidays",
    target: '[data-demo="add-holiday"]',
    title: "Holidays",
    text: "A first day and a number of days: no classes in the timetable, no check-in.",
  },
];
