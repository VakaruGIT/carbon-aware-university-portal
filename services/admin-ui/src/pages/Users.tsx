// Users tab (decisions 043, 046): the logins of the portal, a role filter, pages of 50, a form to
// create a login, and change or delete in each row (not for your own login).
import { type FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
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
import type { Role } from "@/auth/types";
import type { PageProps } from "@/lib/pages";

import {
  MIN_PASSWORD,
  PAGE_SIZE,
  ROLES,
  type User,
  type UserChange,
  type UserPage,
  changeError,
  changeUser,
  createError,
  createUser,
  deleteUser,
  loadUsers,
} from "./users";

type Result = { state: "loading" } | { state: "error" } | ({ state: "ready" } & UserPage);

const SELECT =
  "flex h-9 rounded-md border border-input bg-card px-3 py-1 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

function CreateForm({ session, onCreated }: PageProps & { onCreated: (email: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("student");
  const [personId, setPersonId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await createUser(session, {
        email: email.trim(),
        password,
        role,
        person_id: personId.trim() || null,
      });
      setEmail("");
      setPassword("");
      setPersonId("");
      onCreated(user.email);
    } catch (failure) {
      setError(createError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="max-w-xl" data-demo="create">
      <CardHeader>
        <CardTitle>New login</CardTitle>
        <CardDescription>
          For a student or teacher, add the id of their record in the portal, so they see their own
          data.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form className="grid gap-3" onSubmit={submit}>
          <div className="grid gap-1">
            <Label htmlFor="new-email">E-mail</Label>
            <Input
              id="new-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="grid gap-1">
            <Label htmlFor="new-password">Password (at least {MIN_PASSWORD} characters)</Label>
            <Input
              id="new-password"
              type="password"
              required
              minLength={MIN_PASSWORD}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div className="grid gap-1">
            <Label htmlFor="new-role">Role</Label>
            <select
              id="new-role"
              className={SELECT}
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="new-person">Person id (optional)</Label>
            <Input id="new-person" value={personId} onChange={(e) => setPersonId(e.target.value)} />
          </div>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" disabled={busy} className="justify-self-start">
            Create login
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

type RowMode = "view" | "edit" | "delete";

/** One login: shown, edited in place, or asked "Delete …?" before it goes (decision 046). */
function UserRow({
  login,
  isMe,
  session,
  onChanged,
}: {
  login: User;
  isMe: boolean;
  session: PageProps["session"];
  onChanged: (notice: string) => void;
}) {
  const [mode, setMode] = useState<RowMode>("view");
  const [email, setEmail] = useState(login.email);
  const [role, setRole] = useState<Role>(login.role);
  const [password, setPassword] = useState("");
  const [personId, setPersonId] = useState(login.person_id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  /** Edit starts from the login as it is now: nothing typed earlier (a password) comes back. */
  function startEdit() {
    setEmail(login.email);
    setRole(login.role);
    setPassword("");
    setPersonId(login.person_id ?? "");
    setError(null);
    setMode("edit");
  }

  async function run(action: () => Promise<unknown>, notice: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setPassword("");
      setMode("view");
      onChanged(notice);
    } catch (failure) {
      setError(changeError(failure));
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const change: UserChange = {};
    if (email.trim() !== login.email) change.email = email.trim();
    if (role !== login.role) change.role = role;
    if (password) change.password = password;
    if ((personId.trim() || null) !== login.person_id) change.person_id = personId.trim() || null;
    if (Object.keys(change).length === 0) return setMode("view");
    void run(() => changeUser(session, login.id, change), `${login.email} changed.`);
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
            className="grid gap-2 sm:grid-cols-2"
            onSubmit={save}
            aria-label={`Edit ${login.email}`}
          >
            <div className="grid gap-1">
              <Label htmlFor={`email-${login.id}`}>E-mail</Label>
              <Input
                id={`email-${login.id}`}
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor={`role-${login.id}`}>Role</Label>
              <select
                id={`role-${login.id}`}
                className={SELECT}
                value={role}
                onChange={(e) => setRole(e.target.value as Role)}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-1">
              <Label htmlFor={`password-${login.id}`}>New password (empty: unchanged)</Label>
              <Input
                id={`password-${login.id}`}
                type="password"
                minLength={MIN_PASSWORD}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor={`person-${login.id}`}>Person id (optional)</Label>
              <Input
                id={`person-${login.id}`}
                value={personId}
                onChange={(e) => setPersonId(e.target.value)}
              />
            </div>
            <div className="flex gap-2 sm:col-span-2">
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
        {login.email}
        {isMe && " (you)"}
      </TableCell>
      <TableCell>
        <Badge variant="outline">{login.role}</Badge>
      </TableCell>
      <TableCell>{login.person_id ? "yes" : "no"}</TableCell>
      <TableCell className="text-right whitespace-normal">
        {mode === "delete" ? (
          <span className="inline-flex flex-wrap items-center justify-end gap-2">
            <span className="text-sm">Delete {login.email}?</span>
            <Button
              variant="destructive"
              size="sm"
              disabled={busy}
              onClick={() => run(() => deleteUser(session, login.id), `${login.email} deleted.`)}
            >
              Yes
            </Button>
            <Button variant="outline" size="sm" onClick={() => setMode("view")}>
              No
            </Button>
          </span>
        ) : (
          <span className="inline-flex gap-2">
            {isMe ? (
              <span className="text-sm text-muted-foreground">your login</span>
            ) : (
              <>
                <Button variant="outline" size="sm" onClick={startEdit}>
                  Edit
                </Button>
                <Button variant="outline" size="sm" onClick={() => setMode("delete")}>
                  Delete
                </Button>
              </>
            )}
          </span>
        )}
        {problem}
      </TableCell>
    </TableRow>
  );
}

export default function Users({ user, session }: PageProps) {
  const [role, setRole] = useState<Role | null>(null);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Result>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [created, setCreated] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setResult({ state: "loading" });
    loadUsers(session, role, offset)
      .then((page) => {
        if (cancelled) return;
        // The last login of the last page was deleted: show the page before it.
        if (page.items.length === 0 && offset > 0)
          return setOffset(Math.max(0, offset - PAGE_SIZE));
        setResult({ state: "ready", ...page });
      })
      .catch(() => !cancelled && setResult({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, role, offset, attempt]);

  function onCreated(email: string) {
    setCreated(`${email} can log in now.`);
    setAttempt((n) => n + 1);
  }

  function onChanged(notice: string) {
    setCreated(notice);
    setAttempt((n) => n + 1);
  }

  return (
    <>
      <div className="mb-6 grid gap-1">
        <h1 className="text-2xl font-semibold">Users</h1>
        <p className="text-sm text-muted-foreground">The logins of the portal.</p>
      </div>
      <div className="mb-4 flex items-center gap-2">
        <Label htmlFor="role-filter">Role</Label>
        <select
          id="role-filter"
          className={SELECT}
          value={role ?? ""}
          onChange={(e) => {
            setRole((e.target.value || null) as Role | null);
            setOffset(0);
          }}
        >
          <option value="">all</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
      </div>
      {created && (
        <Alert className="mb-4 max-w-xl">
          <AlertTitle>Done</AlertTitle>
          <AlertDescription>{created}</AlertDescription>
        </Alert>
      )}
      {result.state === "loading" && (
        <div className="mb-6 grid gap-3" aria-busy="true" aria-label="Loading">
          <Skeleton className="h-40 w-full" />
        </div>
      )}
      {result.state === "error" && (
        <Alert variant="destructive" className="mb-6 max-w-xl">
          <AlertTitle>Users not available</AlertTitle>
          <AlertDescription>
            <p>The login service did not answer. Try again in a moment.</p>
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
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>E-mail</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Linked person</TableHead>
                <TableHead className="text-right">Change</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.items.map((u) => (
                <UserRow
                  key={u.id}
                  login={u}
                  isMe={u.id === user.id}
                  session={session}
                  onChanged={onChanged}
                />
              ))}
            </TableBody>
          </Table>
          <div className="mt-3 flex items-center gap-3 text-sm">
            <Button
              variant="outline"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              Previous
            </Button>
            <span>
              {result.total === 0
                ? "No logins"
                : `${offset + 1}–${offset + result.items.length} of ${result.total}`}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={offset + PAGE_SIZE >= result.total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
      <CreateForm user={user} session={session} onCreated={onCreated} />
    </>
  );
}
