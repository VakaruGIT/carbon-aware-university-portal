// Data of the People tab (decision 051): students and teachers of people-service, listed,
// created, changed and deleted through the gateway as the logged-in admin (decision 050).
import { ApiError } from "../auth/api";
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

interface Page<T> {
  items: T[];
  total: number;
}

const PAGE = 200; // the largest page the portal services give (decision 017)

export type Kind = "students" | "teachers";

/** The third column: a student's group, a teacher's department. */
export const EXTRA: Record<Kind, { field: "group" | "department"; label: string }> = {
  students: { field: "group", label: "Group" },
  teachers: { field: "department", label: "Department" },
};

export interface Person {
  id: string;
  name: string;
  email: string;
  group?: string;
  department?: string;
}

export interface PersonFields {
  name: string;
  email: string;
  extra: string; // group or department
}

const path = (kind: Kind) => `/api/people/${kind}`;

/** Every student or every teacher, by name. */
export async function loadPeople(api: Api, kind: Kind): Promise<Person[]> {
  const people: Person[] = [];
  for (let offset = 0; ; offset += PAGE) {
    const page = await api.getJson<Page<Person>>(`${path(kind)}?limit=${PAGE}&offset=${offset}`);
    people.push(...page.items);
    if (page.items.length === 0 || offset + PAGE >= page.total) break;
  }
  return people.sort((a, b) => a.name.localeCompare(b.name));
}

/** The person's third column. */
export const extraOf = (kind: Kind, person: Person): string => person[EXTRA[kind].field] ?? "";

function body(kind: Kind, fields: PersonFields): Record<string, string> {
  return {
    name: fields.name.trim(),
    email: fields.email.trim(),
    [EXTRA[kind].field]: fields.extra.trim(),
  };
}

export function createPerson(api: Api, kind: Kind, fields: PersonFields): Promise<Person> {
  return api.postJson<Person>(path(kind), body(kind, fields));
}

export function changePerson(
  api: Api,
  kind: Kind,
  id: string,
  fields: PersonFields,
): Promise<Person> {
  return api.sendJson<Person>(
    "PATCH",
    `${path(kind)}/${encodeURIComponent(id)}`,
    body(kind, fields),
  );
}

export function deletePerson(api: Api, kind: Kind, id: string): Promise<void> {
  return api.sendJson<void>("DELETE", `${path(kind)}/${encodeURIComponent(id)}`);
}

/** Name or e-mail contains the text (any case); an empty text keeps everyone. */
export function matches(person: Person, text: string): boolean {
  const needle = text.trim().toLowerCase();
  return !needle || person.name.toLowerCase().includes(needle) || person.email.includes(needle);
}

/** The text shown when saving a person fails. */
export function saveError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.type === "email_taken") return "Someone with this e-mail already exists.";
    if (error.status === 404) return "This record does not exist any more. Reload the list.";
    if (error.status === 422) return "Check the fields: a name, a valid e-mail and the last field.";
    if (error.status === 403) return "Only an admin may change people.";
  }
  return "The change could not be saved. Try again in a moment.";
}
