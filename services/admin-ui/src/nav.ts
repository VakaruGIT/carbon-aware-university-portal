// The pages of this UI and their tabs (decision 035). Per UI, like src/pages/: it may differ
// from the other role UIs. The first item is shown after login.
import type { NavItem } from "@/lib/pages";

import Users from "./pages/Users";

export const NAV: NavItem[] = [
  { path: "/users", label: "Users", page: Users }, // decision 043
];
