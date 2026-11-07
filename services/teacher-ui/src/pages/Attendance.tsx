// Attendance tab (decision 039): the teacher's classes with "Start check-in", and the check-in
// screen with the rotating QR of attendance-service (decision 038).
import { QRCodeSVG } from "qrcode.react";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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

import { ApiError } from "../auth/api";
import {
  type CheckInSession,
  type MyClass,
  TIMING,
  checkInLink,
  closeSession,
  dayName,
  isClosed,
  loadClasses,
  openSessionOf,
  readCode,
  readSession,
  startSession,
} from "./attendance";

type Api = PageProps["session"];

export default function Attendance({ user, session }: PageProps) {
  const [params, setParams] = useSearchParams();
  const id = params.get("session");
  const show = useCallback(
    (sessionId: string | null) => setParams(sessionId ? { session: sessionId } : {}),
    [setParams],
  );

  if (!user.person_id) {
    return (
      <Notice title="Nothing to show yet">
        Your login is not linked to a teacher record. Ask the student office to link it.
      </Notice>
    );
  }
  // key: a new session id starts a fresh screen (timers, counts)
  return id ? (
    <CheckInScreen key={id} api={session} id={id} onBack={() => show(null)} />
  ) : (
    <ClassList api={session} teacherId={user.person_id} onShow={show} />
  );
}

function Title({ title, children }: { title: string; children?: string }) {
  return (
    <div className="mb-6 grid gap-1">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children && <p className="text-sm text-muted-foreground">{children}</p>}
    </div>
  );
}

function Notice({ title, children }: { title: string; children: string }) {
  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{children}</CardDescription>
      </CardHeader>
      <CardContent />
    </Card>
  );
}

function Unavailable({ what, retry }: { what: string; retry: () => void }) {
  return (
    <Alert variant="destructive" className="max-w-xl">
      <AlertTitle>{what} not available</AlertTitle>
      <AlertDescription>
        <p>A service of the portal did not answer. Try again in a moment.</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={retry}>
          Try again
        </Button>
      </AlertDescription>
    </Alert>
  );
}

type Loaded = { state: "loading" } | { state: "error" } | { state: "ready"; classes: MyClass[] };

function ClassList({
  api,
  teacherId,
  onShow,
}: {
  api: Api;
  teacherId: string;
  onShow: (id: string) => void;
}) {
  const [result, setResult] = useState<Loaded>({ state: "loading" });
  const [busy, setBusy] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setResult({ state: "loading" });
    loadClasses(api, teacherId)
      .then((classes) => !cancelled && setResult({ state: "ready", classes }))
      .catch(() => !cancelled && setResult({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [api, teacherId, attempt]);

  async function start(classId: string) {
    setBusy(classId);
    setFailure(null);
    try {
      onShow((await startSession(api, classId)).id);
    } catch (error) {
      const type = error instanceof ApiError ? error.type : "";
      const open = type === "session_already_open" ? await openSessionOf(api, classId) : null;
      if (open) {
        onShow(open);
        return;
      }
      setFailure(
        type === "forbidden"
          ? "You do not teach this class."
          : "The check-in could not start. Try again in a moment.",
      );
    } finally {
      setBusy(null);
    }
  }

  const header = <Title title="Attendance">Start a check-in when your class begins.</Title>;
  if (result.state === "loading") {
    return (
      <>
        {header}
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
        {header}
        <Unavailable what="Your classes" retry={() => setAttempt((n) => n + 1)} />
      </>
    );
  }
  if (result.classes.length === 0) {
    return (
      <>
        {header}
        <Notice title="No classes">You teach no weekly classes this semester.</Notice>
      </>
    );
  }
  return (
    <>
      {header}
      {failure && (
        <Alert variant="destructive" className="mb-4 max-w-xl">
          <AlertTitle>Check-in not started</AlertTitle>
          <AlertDescription>{failure}</AlertDescription>
        </Alert>
      )}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Subject</TableHead>
            <TableHead>Day</TableHead>
            <TableHead>Time</TableHead>
            <TableHead>Room</TableHead>
            <TableHead>
              <span className="sr-only">Check-in</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {result.classes.map((c) => (
            <TableRow key={c.id}>
              <TableCell className="font-medium">{c.subject}</TableCell>
              <TableCell>{dayName(c.weekday)}</TableCell>
              <TableCell>
                {c.start}–{c.end}
              </TableCell>
              <TableCell>{c.room}</TableCell>
              <TableCell className="text-right">
                {c.openSession ? (
                  <Button size="sm" variant="outline" onClick={() => onShow(c.openSession!)}>
                    Show QR
                  </Button>
                ) : (
                  <Button size="sm" disabled={busy !== null} onClick={() => start(c.id)}>
                    {busy === c.id ? "Starting…" : "Start check-in"}
                  </Button>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </>
  );
}

function CheckInScreen({ api, id, onBack }: { api: Api; id: string; onBack: () => void }) {
  const [info, setInfo] = useState<CheckInSession | null>(null);
  const [failed, setFailed] = useState(false);
  const [closed, setClosed] = useState(false);
  const [code, setCode] = useState<{ value: string; expiresAt: number } | null>(null);
  const [, setTick] = useState(0);
  const [attempt, setAttempt] = useState(0);

  // The counts: now, then every TIMING.countsMs while the screen is open.
  useEffect(() => {
    let cancelled = false;
    const refresh = () =>
      readSession(api, id)
        .then((s) => {
          if (cancelled) return;
          setInfo(s);
          setFailed(false);
          if (isClosed(s)) setClosed(true);
        })
        .catch(() => !cancelled && setFailed(true));
    void refresh();
    const timer = setInterval(refresh, TIMING.countsMs);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [api, id, attempt]);

  // The code: fetched again when it runs out; stops when the session is closed.
  useEffect(() => {
    if (closed) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const next = () =>
      readCode(api, id)
        .then((c) => {
          if (cancelled) return;
          const wait = Math.max(1, c.expires_in) * TIMING.secondMs;
          setCode({ value: c.code, expiresAt: Date.now() + wait });
          timer = setTimeout(next, wait);
        })
        .catch((error) => {
          if (cancelled) return;
          if (error instanceof ApiError && error.type === "session_closed") {
            setClosed(true);
            void readSession(api, id).then((s) => !cancelled && setInfo(s));
            return;
          }
          timer = setTimeout(next, 2 * TIMING.secondMs); // a passing outage: try again
        });
    void next();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [api, id, closed]);

  // Redraw the countdown.
  useEffect(() => {
    const timer = setInterval(() => setTick((n) => n + 1), TIMING.secondMs);
    return () => clearInterval(timer);
  }, []);

  async function end() {
    try {
      setInfo(await closeSession(api, id));
      setClosed(true);
    } catch {
      setFailed(true);
    }
  }

  const back = (
    <Button variant="ghost" size="sm" className="mb-4" onClick={onBack}>
      ‹ My classes
    </Button>
  );
  if (info === null) {
    return (
      <>
        {back}
        {failed ? (
          <Unavailable what="The check-in" retry={() => setAttempt((n) => n + 1)} />
        ) : (
          <Skeleton className="h-80 w-80" aria-label="Loading" />
        )}
      </>
    );
  }
  const present = `Present: ${info.check_in_count} of ${info.roster_size}`;
  if (closed) {
    return (
      <>
        {back}
        <Title title="Check-in closed">{present}</Title>
      </>
    );
  }
  const seconds = code
    ? Math.max(0, Math.ceil((code.expiresAt - Date.now()) / TIMING.secondMs))
    : null;
  return (
    <>
      {back}
      <Title title="Check-in open">Students scan the code with the student portal.</Title>
      <div className="grid max-w-md gap-4">
        <Card>
          <CardContent className="grid place-items-center gap-3 pt-6">
            {code ? (
              <QRCodeSVG
                value={checkInLink(code.value)}
                level="M"
                marginSize={2}
                size={320}
                className="h-auto w-full"
                aria-label="Check-in QR code"
                role="img"
              />
            ) : (
              <Skeleton className="aspect-square w-full" aria-label="Loading" />
            )}
            {seconds !== null && (
              <p className="text-sm text-muted-foreground">Changes in {seconds} s</p>
            )}
            {code && (
              // The same link as text: to test on one computer, or when a camera cannot read it.
              <a
                href={checkInLink(code.value)}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm text-primary underline underline-offset-4"
              >
                Open check-in link
              </a>
            )}
          </CardContent>
        </Card>
        <p className="text-lg font-semibold" aria-live="polite">
          {present}
        </p>
        {failed && (
          <p className="text-sm text-destructive">The counts could not be updated; retrying.</p>
        )}
        <Button variant="destructive" onClick={end}>
          End check-in
        </Button>
      </div>
    </>
  );
}
