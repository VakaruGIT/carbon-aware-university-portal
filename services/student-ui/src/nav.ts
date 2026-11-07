// The pages of this UI and their tabs (decision 035). Per UI, like src/pages/: it may differ
// from the other role UIs. The first item is shown after login.
import type { NavItem } from "@/lib/pages";

import CheckIn from "./pages/CheckIn";
import Courses from "./pages/Courses";
import Profile from "./pages/Profile";
import Programme from "./pages/Programme";
import Timetable from "./pages/Timetable";

export const NAV: NavItem[] = [
  { path: "/timetable", label: "Timetable", page: Timetable },
  { path: "/courses", label: "My courses", page: Courses },
  { path: "/programme", label: "My programme", page: Programme },
  { path: "/profile", label: "Profile", page: Profile },
  { path: "/check-in", label: "Check-in", page: CheckIn }, // decision 040
];
