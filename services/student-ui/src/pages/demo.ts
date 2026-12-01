// Steps of Enter demo in the student portal (README -> Demo mode). Per UI, like the pages.
import type { DemoStep } from "@/lib/demo";

export const DEMO: DemoStep[] = [
  {
    path: "/timetable",
    target: "main",
    title: "Your week",
    text: "Your classes this week, read from three services in one view.",
  },
  {
    path: "/timetable",
    target: '[data-demo="holiday"]',
    title: "A holiday",
    text: "Days the admin sets as holidays show here, without classes.",
  },
  {
    path: "/courses",
    target: "main table",
    title: "Your courses",
    text: "The courses of your programme and semester, with ECTS and teacher.",
  },
  {
    path: "/check-in",
    target: "main",
    title: "Check in",
    text: "Scanning the teacher's QR code opens this page and checks you in at once.",
  },
];
