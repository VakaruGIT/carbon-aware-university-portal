// Holidays tab (decision 052): days without classes. The admin picks a first day in the calendar
// and a number of days; the student timetable shows them and no check-in starts on them.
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
  type Holiday,
  MAX_DAYS,
  createHoliday,
  deleteHoliday,
  formatDay,
  loadHolidays,
  saveError,
} from "./holidays";

type Result = { state: "loading" } | { state: "error" } | { state: "ready"; holidays: Holiday[] };

function CreateForm({
  session,
  onCreated,
}: Pick<PageProps, "session"> & { onCreated: (notice: string) => void }) {
  const [name, setName] = useState("");
  const [start, setStart] = useState("");
  const [days, setDays] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const holiday = await createHoliday(session, {
        name,
        start_date: start,
        days: Number(days),
      });
      setName("");
      setStart("");
      setDays("1");
      onCreated(
        `${holiday.name}: ${formatDay(holiday.start_date)} – ${formatDay(holiday.end_date)}.`,
      );
    } catch (failure) {
      setError(saveError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="max-w-xl" data-demo="add-holiday">
      <CardHeader>
        <CardTitle>New holiday</CardTitle>
        <CardDescription>
          No classes and no check-in on these days. Weekends inside count as days.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form className="grid gap-3" onSubmit={submit} aria-label="New holiday">
          <div className="grid gap-1">
            <Label htmlFor="holiday-name">Name</Label>
            <Input
              id="holiday-name"
              required
              placeholder="Winter break"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="grid gap-1">
              <Label htmlFor="holiday-start">First day</Label>
              <Input
                id="holiday-start"
                type="date"
                required
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor="holiday-days">Number of days</Label>
              <Input
                id="holiday-days"
                type="number"
                required
                min={1}
                max={MAX_DAYS}
                value={days}
                onChange={(e) => setDays(e.target.value)}
              />
            </div>
          </div>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" disabled={busy} className="justify-self-start">
            Add holiday
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function HolidayRow({
  holiday,
  session,
  onChanged,
}: Pick<PageProps, "session"> & { holiday: Holiday; onChanged: (notice: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await deleteHoliday(session, holiday.id);
      onChanged(`${holiday.name} deleted.`);
    } catch (failure) {
      setError(saveError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <TableRow>
      <TableCell className="font-medium">{holiday.name}</TableCell>
      <TableCell>{formatDay(holiday.start_date)}</TableCell>
      <TableCell>{formatDay(holiday.end_date)}</TableCell>
      <TableCell>{holiday.days}</TableCell>
      <TableCell className="text-right whitespace-normal">
        {asking ? (
          <span className="inline-flex flex-wrap items-center justify-end gap-2">
            <span className="text-sm">Delete {holiday.name}?</span>
            <Button variant="destructive" size="sm" disabled={busy} onClick={remove}>
              Yes
            </Button>
            <Button variant="outline" size="sm" onClick={() => setAsking(false)}>
              No
            </Button>
          </span>
        ) : (
          <Button variant="outline" size="sm" onClick={() => setAsking(true)}>
            Delete
          </Button>
        )}
        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}
      </TableCell>
    </TableRow>
  );
}

export default function Holidays({ session }: PageProps) {
  const [result, setResult] = useState<Result>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setResult({ state: "loading" });
    loadHolidays(session)
      .then((holidays) => !cancelled && setResult({ state: "ready", holidays }))
      .catch(() => !cancelled && setResult({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, attempt]);

  function onChanged(text: string) {
    setNotice(text);
    setAttempt((n) => n + 1);
  }

  return (
    <>
      <div className="mb-6 grid gap-1">
        <h1 className="text-2xl font-semibold">Holidays</h1>
        <p className="text-sm text-muted-foreground">
          Days without classes. Students see them in their timetable.
        </p>
      </div>
      {notice && (
        <Alert className="mb-4 max-w-xl">
          <AlertTitle>Done</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}
      {result.state === "loading" && (
        <div className="mb-6 grid gap-3" aria-busy="true" aria-label="Loading">
          <Skeleton className="h-24 w-full" />
        </div>
      )}
      {result.state === "error" && (
        <Alert variant="destructive" className="mb-6 max-w-xl">
          <AlertTitle>Holidays not available</AlertTitle>
          <AlertDescription>
            <p>schedule-service did not answer. Try again in a moment.</p>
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
      {result.state === "ready" && result.holidays.length === 0 && (
        <p className="mb-6 text-muted-foreground">No holidays yet.</p>
      )}
      {result.state === "ready" && result.holidays.length > 0 && (
        <div className="mb-6">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>First day</TableHead>
                <TableHead>Last day</TableHead>
                <TableHead>Days</TableHead>
                <TableHead className="text-right">Change</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.holidays.map((h) => (
                <HolidayRow key={h.id} holiday={h} session={session} onChanged={onChanged} />
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <CreateForm session={session} onCreated={onChanged} />
    </>
  );
}
