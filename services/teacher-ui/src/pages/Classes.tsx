// Classes tab (UC12): the teacher's weekly classes and a form to add one for an own course.
// schedule-service checks the rest (decision 032): course exists, room and teacher are free.
import { type FormEvent, useEffect, useState } from "react";

import { ApiError } from "@/auth/api";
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

import { dayName, loadClasses, type MyClass } from "./attendance";
import { type Choices, createClass, loadChoices, type Weekday, WEEKDAYS } from "./classes";

type Result =
  | { state: "loading" }
  | { state: "error" }
  | { state: "ready"; classes: MyClass[]; choices: Choices };

const SELECT =
  "flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

/** The text shown when the class was not saved. schedule-service's own text explains a 409. */
function whyNot(error: unknown): string {
  if (error instanceof ApiError && (error.status === 409 || error.status === 422)) {
    return error.message;
  }
  if (error instanceof ApiError && error.status === 403) {
    return "Your login may not add classes.";
  }
  return "The class was not saved. Try again in a moment.";
}

function Header() {
  return (
    <div className="mb-6 grid gap-1">
      <h1 className="text-2xl font-semibold">Classes</h1>
      <p className="text-sm text-muted-foreground">
        Your weekly classes this semester. Add a class for one of your courses; the room and you
        must be free at that time.
      </p>
    </div>
  );
}

function AddClass({
  session,
  choices,
  onAdded,
}: Pick<PageProps, "session"> & { choices: Choices; onAdded: () => void }) {
  const [course, setCourse] = useState(choices.courses[0]?.id ?? "");
  const [room, setRoom] = useState(choices.rooms[0]?.id ?? "");
  const [weekday, setWeekday] = useState<Weekday>("monday");
  const [start, setStart] = useState("08:00");
  const [end, setEnd] = useState("09:30");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (choices.courses.length === 0) {
    return (
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>No courses</CardTitle>
          <CardDescription>
            You teach no course yet, so there is nothing to add a class for.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await createClass(session, {
        course_id: course,
        room_id: room,
        weekday,
        start_time: start,
        end_time: end,
      });
      onAdded();
    } catch (failure) {
      setError(whyNot(failure));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="max-w-xl" data-demo="add-class">
      <CardHeader>
        <CardTitle>Add a class</CardTitle>
      </CardHeader>
      <CardContent>
        <form className="grid gap-3" onSubmit={submit}>
          <div className="grid gap-1">
            <Label htmlFor="class-course">Course</Label>
            <select
              id="class-course"
              className={SELECT}
              value={course}
              onChange={(e) => setCourse(e.target.value)}
            >
              {choices.courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="class-room">Room</Label>
            <select
              id="class-room"
              className={SELECT}
              value={room}
              onChange={(e) => setRoom(e.target.value)}
            >
              {choices.rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="grid gap-1">
              <Label htmlFor="class-day">Day</Label>
              <select
                id="class-day"
                className={SELECT}
                value={weekday}
                onChange={(e) => setWeekday(e.target.value as Weekday)}
              >
                {WEEKDAYS.map((d) => (
                  <option key={d} value={d}>
                    {dayName(d)}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-1">
              <Label htmlFor="class-start">Start</Label>
              <Input
                id="class-start"
                type="time"
                required
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor="class-end">End</Label>
              <Input
                id="class-end"
                type="time"
                required
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />
            </div>
          </div>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Add class"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

export default function Classes({ user, session }: PageProps) {
  const [result, setResult] = useState<Result>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [added, setAdded] = useState(false);
  const teacherId = user.person_id;

  useEffect(() => {
    if (!teacherId) return;
    let cancelled = false;
    Promise.all([loadClasses(session, teacherId), loadChoices(session, teacherId)])
      .then(([classes, choices]) => !cancelled && setResult({ state: "ready", classes, choices }))
      .catch(() => !cancelled && setResult({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, teacherId, attempt]);

  if (!teacherId) {
    return (
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>Nothing to show yet</CardTitle>
          <CardDescription>
            Your login is not linked to a teacher record. Ask the student office to link it.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }
  if (result.state === "loading") {
    return (
      <>
        <Header />
        <div className="grid gap-3" aria-busy="true" aria-label="Loading">
          <Skeleton className="h-8 w-1/3" />
          <Skeleton className="h-40 w-full" />
        </div>
      </>
    );
  }
  if (result.state === "error") {
    return (
      <>
        <Header />
        <Alert variant="destructive" className="max-w-xl">
          <AlertTitle>Classes not available</AlertTitle>
          <AlertDescription>
            <p>A service of the portal did not answer. Try again in a moment.</p>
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
      </>
    );
  }
  return (
    <>
      <Header />
      {added && (
        <Alert className="mb-4 max-w-xl">
          <AlertDescription>The class was added.</AlertDescription>
        </Alert>
      )}
      {result.classes.length === 0 ? (
        <p className="mb-6 text-sm text-muted-foreground">You have no classes yet.</p>
      ) : (
        <Table className="mb-6">
          <TableHeader>
            <TableRow>
              <TableHead>Day</TableHead>
              <TableHead>Time</TableHead>
              <TableHead>Course</TableHead>
              <TableHead>Room</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {result.classes.map((c) => (
              <TableRow key={c.id}>
                <TableCell>{dayName(c.weekday)}</TableCell>
                <TableCell>
                  {c.start}–{c.end}
                </TableCell>
                <TableCell className="font-medium">{c.subject}</TableCell>
                <TableCell>{c.room}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <AddClass
        session={session}
        choices={result.choices}
        onAdded={() => {
          setAdded(true);
          setAttempt((n) => n + 1);
        }}
      />
    </>
  );
}
