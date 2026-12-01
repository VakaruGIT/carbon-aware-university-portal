// The pages of this UI and their tabs (decision 035). Per UI, like src/pages/: it may differ
// from the other role UIs. The first item is shown after login.
import type { NavItem } from "@/lib/pages";

import Attendance from "./pages/Attendance";
import Classes from "./pages/Classes";
import Me from "./pages/Me";
import Warnings from "./pages/Warnings";

export const NAV: NavItem[] = [
  { path: "/home", label: "Home", page: Me },
  { path: "/attendance", label: "Attendance", page: Attendance }, // decision 039
  { path: "/classes", label: "Classes", page: Classes }, // UC12
  { path: "/warnings", label: "Warnings", page: Warnings }, // decision 042
];
