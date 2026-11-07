// The only file that differs between the role UIs (decision 026). Every other file of this
// folder is the same in teacher-ui and student-ui; deploy/tests/test_web_uis.py checks it.

import { type KeepLogin, ROLES, type Role } from "./auth/types";

export const PORTAL = {
  role: "student" as Role,
  title: "Student portal",
  deniedText: "This portal is for students.",
  storageKey: "student-ui.refresh_token",
  // tab: sessionStorage, closing the tab logs out (decision 022);
  // device: localStorage, so a check-in link opened in a new tab is logged in (decision 040).
  keepLogin: "device" as KeepLogin,
};

/** The roles this UI refuses (they log in at their own portal). */
export const OTHER_ROLES: Role[] = ROLES.filter((role) => role !== PORTAL.role);
