// People tab (decision 051): students and teachers of people-service. A switch picks the list, a
// search filters it, each row can be changed or deleted, and a form adds a person.
import { type FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { PageProps } from "@/lib/pages";

import {
  EXTRA,
  type Kind,
  type Person,
  type PersonFields,
  changePerson,
  createPerson,
  deletePerson,
  extraOf,
  loadPeople,
  matches,
  saveError,
} from "./people";

type Result = { state: "loading" } | { state: "error" } | { state: "ready"; people: Person[] };

const SINGULAR: Record<Kind, string> = { students: "student", teachers: "teacher" };

function Fields({
  kind,
  idPrefix,
  fields,
  onChange,
}: {
  kind: Kind;
  idPrefix: string;
  fields: PersonFields;
  onChange: (fields: PersonFields) => void;
}) {
  return (
    <>
      <div className="grid gap-1">
        <Label htmlFor={`${idPrefix}-name`}>Name</Label>
        <Input
          id={`${idPrefix}-name`}
          required
          value={fields.name}
          onChange={(e) => onChange({ ...fields, name: e.target.value })}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor={`${idPrefix}-email`}>E-mail</Label>
        <Input
          id={`${idPrefix}-email`}
          type="email"
          required
          value={fields.email}
          onChange={(e) => onChange({ ...fields, email: e.target.value })}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor={`${idPrefix}-extra`}>{EXTRA[kind].label}</Label>
        <Input
          id={`${idPrefix}-extra`}
          required
          value={fields.extra}
          onChange={(e) => onChange({ ...fields, extra: e.target.value })}
        />
      </div>
    </>
  );
}

const EMPTY: PersonFields = { name: "", email: "", extra: "" };

function CreateForm({
  kind,
  session,
  onCreated,
}: Pick<PageProps, "session"> & { kind: Kind; onCreated: (notice: string) => void }) {
  const [fields, setFields] = useState<PersonFields>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const person = await createPerson(session, kind, fields);
      setFields(EMPTY);
      onCreated(`${person.name} added. Id for a login on the Users page: ${person.id}`);
    } catch (failure) {
      setError(saveError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="max-w-xl" data-demo="add-person">
      <CardHeader>
        <CardTitle>New {SINGULAR[kind]}</CardTitle>
        <CardDescription>
          The login comes separately, on the Users page, with the id of the new record.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form className="grid gap-3" onSubmit={submit} aria-label={`New ${SINGULAR[kind]}`}>
          <Fields kind={kind} idPrefix="new" fields={fields} onChange={setFields} />
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" disabled={busy} className="justify-self-start">
            Add {SINGULAR[kind]}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

type RowMode = "view" | "edit" | "delete";

function PersonRow({
  kind,
  person,
  session,
  onChanged,
}: Pick<PageProps, "session"> & {
  kind: Kind;
  person: Person;
  onChanged: (notice: string) => void;
}) {
  const current = (): PersonFields => ({
    name: person.name,
    email: person.email,
    extra: extraOf(kind, person),
  });
  const [mode, setMode] = useState<RowMode>("view");
  const [fields, setFields] = useState<PersonFields>(current);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>, notice: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setMode("view");
      onChanged(notice);
    } catch (failure) {
      setError(saveError(failure));
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    void run(() => changePerson(session, kind, person.id, fields), `${fields.name} changed.`);
  }

  const problem = error && (
    <p className="text-sm text-destructive" role="alert">
      {error}
    </p>
  );

  if (mode === "edit") {
    return (
      <TableRow>
        <TableCell colSpan={4}>
          <form
            className="grid gap-2 sm:grid-cols-3"
            onSubmit={save}
            aria-label={`Edit ${person.name}`}
          >
            <Fields kind={kind} idPrefix={person.id} fields={fields} onChange={setFields} />
            <div className="flex gap-2 sm:col-span-3">
              <Button type="submit" size="sm" disabled={busy}>
                Save
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={() => setMode("view")}>
                Cancel
              </Button>
            </div>
            {problem}
          </form>
        </TableCell>
      </TableRow>
    );
  }
  return (
    <TableRow>
      <TableCell className="font-medium">
        {person.name}
        <div className="font-mono text-xs text-muted-foreground">{person.id}</div>
      </TableCell>
      <TableCell>{person.email}</TableCell>
      <TableCell>{extraOf(kind, person)}</TableCell>
      <TableCell className="text-right whitespace-normal">
        {mode === "delete" ? (
          <span className="inline-flex flex-wrap items-center justify-end gap-2">
            <span className="text-sm">
              Delete {person.name}?
              {kind === "teachers"
                ? " Their courses keep the id."
                : " Their enrolments keep the id."}
            </span>
            <Button
              variant="destructive"
              size="sm"
              disabled={busy}
              onClick={() =>
                run(() => deletePerson(session, kind, person.id), `${person.name} deleted.`)
              }
            >
              Yes
            </Button>
            <Button variant="outline" size="sm" onClick={() => setMode("view")}>
              No
            </Button>
          </span>
        ) : (
          <span className="inline-flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setFields(current());
                setError(null);
                setMode("edit");
              }}
            >
              Edit
            </Button>
            <Button variant="outline" size="sm" onClick={() => setMode("delete")}>
              Delete
            </Button>
          </span>
        )}
        {problem}
      </TableCell>
    </TableRow>
  );
}

export default function People({ session }: PageProps) {
  const [kind, setKind] = useState<Kind>("students");
  const [result, setResult] = useState<Result>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setResult({ state: "loading" });
    loadPeople(session, kind)
      .then((people) => !cancelled && setResult({ state: "ready", people }))
      .catch(() => !cancelled && setResult({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, kind, attempt]);

  function onChanged(text: string) {
    setNotice(text);
    setAttempt((n) => n + 1);
  }

  const shown = result.state === "ready" ? result.people.filter((p) => matches(p, filter)) : [];

  return (
    <>
      <div className="mb-6 grid gap-1">
        <h1 className="text-2xl font-semibold">People</h1>
        <p className="text-sm text-muted-foreground">
          The students and teachers of the university.
        </p>
      </div>
      <div className="mb-4 flex flex-wrap items-end gap-3" data-demo="people">
        <div className="inline-flex gap-1" role="group" aria-label="Show">
          {(["students", "teachers"] as Kind[]).map((k) => (
            <Button
              key={k}
              size="sm"
              variant={k === kind ? "default" : "outline"}
              aria-pressed={k === kind}
              onClick={() => {
                setKind(k);
                setNotice(null);
              }}
            >
              {k === "students" ? "Students" : "Teachers"}
            </Button>
          ))}
        </div>
        <div className="grid gap-1">
          <Label htmlFor="people-filter">Find</Label>
          <Input
            id="people-filter"
            placeholder="Name or e-mail"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
      </div>
      {notice && (
        <Alert className="mb-4 max-w-xl">
          <AlertTitle>Done</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}
      {result.state === "loading" && (
        <div className="mb-6 grid gap-3" aria-busy="true" aria-label="Loading">
          <Skeleton className="h-40 w-full" />
        </div>
      )}
      {result.state === "error" && (
        <Alert variant="destructive" className="mb-6 max-w-xl">
          <AlertTitle>People not available</AlertTitle>
          <AlertDescription>
            <p>people-service did not answer. Try again in a moment.</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={() => setAttempt((n) => n + 1)}
            >
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {result.state === "ready" && (
        <div className="mb-6">
          <p className="mb-2 text-sm text-muted-foreground">
            {shown.length} of {result.people.length} {kind}
          </p>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name and id</TableHead>
                <TableHead>E-mail</TableHead>
                <TableHead>{EXTRA[kind].label}</TableHead>
                <TableHead className="text-right">Change</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shown.map((p) => (
                <PersonRow
                  key={p.id}
                  kind={kind}
                  person={p}
                  session={session}
                  onChanged={onChanged}
                />
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <CreateForm key={kind} kind={kind} session={session} onCreated={onChanged} />
    </>
  );
}
