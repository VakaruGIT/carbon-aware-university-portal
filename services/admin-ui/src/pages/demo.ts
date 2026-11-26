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
];
