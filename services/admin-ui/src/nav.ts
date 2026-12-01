// The pages of this UI and their tabs (decision 035). Per UI, like src/pages/: it may differ
// from the other role UIs. The first item is shown after login.
import type { NavItem } from "@/lib/pages";

import Enrolments from "./pages/Enrolments";
import Holidays from "./pages/Holidays";
import People from "./pages/People";
import Users from "./pages/Users";

export const NAV: NavItem[] = [
  { path: "/users", label: "Users", page: Users }, // decision 043
  { path: "/people", label: "People", page: People }, // decision 051
  { path: "/enrolments", label: "Enrolments", page: Enrolments }, // UC13
  { path: "/holidays", label: "Holidays", page: Holidays }, // decision 052
];
