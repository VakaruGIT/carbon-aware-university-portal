// Data of the Holidays tab (decision 052): days without classes in schedule-service, set by the
// admin as a first day and a number of days.
import { ApiError } from "../auth/api";
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

export const MAX_DAYS = 60; // the schedule-service rule

export interface Holiday {
  id: string;
  name: string;
  start_date: string; // "2026-12-21"
  end_date: string;
  days: number;
}

export interface NewHoliday {
  name: string;
  start_date: string;
  days: number;
}

const PATH = "/api/schedule/holidays";

/** Every holiday, by first day. */
export async function loadHolidays(api: Api): Promise<Holiday[]> {
  const page = await api.getJson<{ items: Holiday[] }>(`${PATH}?limit=200`);
  return page.items;
}

export function createHoliday(api: Api, holiday: NewHoliday): Promise<Holiday> {
  return api.postJson<Holiday>(PATH, { ...holiday, name: holiday.name.trim() });
}

export function deleteHoliday(api: Api, id: string): Promise<void> {
  return api.sendJson<void>("DELETE", `${PATH}/${encodeURIComponent(id)}`);
}

/** "2026-12-21" -> "21 Dec 2026", without time zones. */
export function formatDay(value: string): string {
  const [y, m, d] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(y, m - 1, d));
}

/** The text shown when saving fails. */
export function saveError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 422)
      return `Check the fields: a name, a first day and 1 to ${MAX_DAYS} days.`;
    if (error.status === 404) return "This holiday does not exist any more. Reload the list.";
  }
  return "The holiday could not be saved. Try again in a moment.";
}
