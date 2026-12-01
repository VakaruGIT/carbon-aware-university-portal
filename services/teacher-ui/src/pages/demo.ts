// Steps of Enter demo in the teacher portal (README -> Demo mode). Per UI, like the pages.
import type { DemoStep } from "@/lib/demo";

export const DEMO: DemoStep[] = [
  {
    path: "/attendance",
    target: "main table",
    title: "Your classes",
    text: "Every class you teach this semester.",
  },
  {
    path: "/attendance",
    target: "main tbody tr:first-child button",
    title: "Start a check-in",
    text: "Press Start check-in. Students then scan the QR code with their phone.",
  },
  {
    target: '[data-demo="qr"]',
    title: "A changing QR code",
    text: "The code changes every few seconds, so a photo of it stops working.",
  },
  {
    target: '[data-demo="names"]',
    title: "Who is here",
    text: "Present and missing students update by themselves.",
  },
  {
    path: "/classes",
    target: '[data-demo="add-class"]',
    title: "Add a class",
    text: "A weekly class for a course you teach. A busy room or teacher is refused with the reason.",
  },
  {
    path: "/warnings",
    target: "main table",
    title: "AI: unusual attendance",
    text: "When power is green, an Isolation Forest flags unusual attendance.",
  },
  {
    path: "/warnings",
    target: "main tbody tr:first-child td:last-child",
    title: "Why this student",
    text: "An LLM writes the reason from numbers only, never names. Standard text: the fallback.",
  },
];
