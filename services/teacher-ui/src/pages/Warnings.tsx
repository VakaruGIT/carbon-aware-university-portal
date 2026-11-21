// Warnings tab (decision 042): students whose attendance looks unusual, found by the night scan
// of anomaly-service, with the reason. A hint for the teacher, not a verdict.
import { useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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

import { type Warnings as Loaded, loadWarnings, percent } from "./warnings";

type Result = { state: "loading" } | { state: "error" } | ({ state: "ready" } & Loaded);

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

function Header({ scannedAt }: { scannedAt?: string | null }) {
  return (
    <div className="mb-6 grid gap-1">
      <h1 className="text-2xl font-semibold">Attendance warnings</h1>
      <p className="text-sm text-muted-foreground">
        Students whose attendance looks unusual in your courses, found by the nightly AI scan. A
        hint to talk to them, not a verdict.
        {scannedAt && <> Last scan: {when(scannedAt)}.</>}
      </p>
    </div>
  );
}

export default function Warnings({ user, session }: PageProps) {
  const [result, setResult] = useState<Result>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const teacherId = user.person_id;

  useEffect(() => {
    if (!teacherId) return;
    let cancelled = false;
    setResult({ state: "loading" });
    loadWarnings(session, teacherId)
      .then((loaded) => !cancelled && setResult({ state: "ready", ...loaded }))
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
          <AlertTitle>Warnings not available</AlertTitle>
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
  if (result.items.length === 0) {
    return (
      <>
        <Header />
        <Card className="max-w-xl">
          <CardHeader>
            <CardTitle>No warnings</CardTitle>
            <CardDescription>The last scan found nothing unusual in your courses.</CardDescription>
          </CardHeader>
        </Card>
      </>
    );
  }
  return (
    <>
      <Header scannedAt={result.scannedAt} />
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Student</TableHead>
            <TableHead>Course</TableHead>
            <TableHead>Attended</TableHead>
            <TableHead>Why</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {result.items.map((w) => (
            <TableRow key={w.id}>
              <TableCell className="font-medium">{w.student}</TableCell>
              <TableCell>{w.course}</TableCell>
              <TableCell>
                {percent(w.figures.rate)}
                <span className="block text-xs text-muted-foreground">
                  class {percent(w.figures.class_rate)}
                </span>
              </TableCell>
              <TableCell className="whitespace-normal">
                {w.reason}{" "}
                <Badge variant={w.byLlm ? "secondary" : "outline"}>
                  {w.byLlm ? "AI text" : "Standard text"}
                </Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </>
  );
}
