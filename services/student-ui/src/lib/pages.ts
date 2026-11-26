// What a page of a role UI gets, and how `src/nav.ts` lists the pages (decision 035).
// Shared file: the pages and nav.ts are per UI, this contract is the same everywhere.
import type { ComponentType } from "react";

import type { Me } from "../auth/types";
import type { Session } from "../auth/session";

export interface PageProps {
  user: Me;
  /** Calls APIs as the logged-in user (`getJson("/api/curriculum/...")`, `postJson(...)`). */
  session: Pick<Session, "getJson" | "postJson" | "sendJson">;
}

export interface NavItem {
  /** URL path, e.g. "/timetable". The first item is the page shown after login. */
  path: string;
  /** Tab label in the top bar (tabs are hidden while a UI has one page). */
  label: string;
  page: ComponentType<PageProps>;
}
