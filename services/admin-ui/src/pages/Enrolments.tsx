// Enrolments tab (UC13): the admin picks a student, sees their programme, semester and courses,
// and enrols them in a course of that programme and semester. curriculum-service checks the rule.
import { type FormEvent, useEffect, useState } from "react";

import { ApiError } from "@/auth/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import type { PageProps } from "@/lib/pages";

import { enrol, loadStudents, loadStudy, type Student, type Study } from "./enrolments";

const SELECT =
  "flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

type Students = { state: "loading" } | { state: "error" } | { state: "ready"; items: Student[] };
type StudyState =
  | { state: "none" }
  | { state: "loading" }
  | { state: "error" }
  | { state: "ready"; study: Study | null };

/** The text shown when the enrolment was refused. curriculum-service's own text explains why. */
function whyNot(error: unknown): string {
  if (error instanceof ApiError && (error.status === 409 || error.status === 422)) {
    return error.message;
  }
  if (error instanceof ApiError && error.status === 403) {
    return "Only admins may enrol students.";
  }
  return "The enrolment was not saved. Try again in a moment.";
}

function Header() {
  return (
    <div className="mb-6 grid gap-1">
      <h1 className="text-2xl font-semibold">Enrolments</h1>
      <p className="text-sm text-muted-foreground">
        Enrol a student in a course of their programme and semester. The course's classes then
        appear in the student's week.
      </p>
    </div>
  );
}

function StudyCard({
  session,
  studentId,
  study,
  onEnrolled,
}: Pick<PageProps, "session"> & { studentId: string; study: Study; onEnrolled: () => void }) {
  const [course, setCourse] = useState(study.open[0]?.id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await enrol(session, studentId, course);
      onEnrolled();
    } catch (failure) {
      setError(whyNot(failure));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle>{study.programme}</CardTitle>
        <CardDescription>
          Semester number {study.semesterNumber}
          {study.semester && <>, {study.semester}</>}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div>
          <p className="mb-1 text-sm font-medium">Courses this semester</p>
          {study.enrolled.length === 0 ? (
            <p className="text-sm text-muted-foreground">None yet.</p>
          ) : (
            <ul className="list-disc pl-5 text-sm">
              {study.enrolled.map((c) => (
                <li key={c.id}>{c.label}</li>
              ))}
            </ul>
          )}
        </div>
        {study.open.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No other course of this programme and semester to enrol in.
          </p>
        ) : (
          <form className="grid gap-3" onSubmit={submit}>
            <div className="grid gap-1">
              <Label htmlFor="enrol-course">Course</Label>
              <select
                id="enrol-course"
                className={SELECT}
                value={course}
                onChange={(e) => setCourse(e.target.value)}
              >
                {study.open.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            {error && (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}
            <Button type="submit" disabled={saving}>
              {saving ? "Saving…" : "Enrol"}
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  );
}

export default function Enrolments({ session }: PageProps) {
  const [students, setStudents] = useState<Students>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState("");
  const [studentId, setStudentId] = useState("");
  const [study, setStudy] = useState<StudyState>({ state: "none" });
  const [reload, setReload] = useState(0);
  const [enrolled, setEnrolled] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadStudents(session)
      .then((items) => !cancelled && setStudents({ state: "ready", items }))
      .catch(() => !cancelled && setStudents({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, attempt]);

  useEffect(() => {
    if (!studentId) return;
    let cancelled = false;
    setStudy({ state: "loading" });
    loadStudy(session, studentId)
      .then((loaded) => !cancelled && setStudy({ state: "ready", study: loaded }))
      .catch(() => !cancelled && setStudy({ state: "error" }));
    return () => {
      cancelled = true;
    };
  }, [session, studentId, reload]);

  if (students.state === "loading") {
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
  if (students.state === "error") {
    return (
      <>
        <Header />
        <Alert variant="destructive" className="max-w-xl">
          <AlertTitle>Students not available</AlertTitle>
          <AlertDescription>
            <p>A service of the portal did not answer. Try again in a moment.</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={() => {
                setStudents({ state: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      </>
    );
  }

  const needle = filter.trim().toLowerCase();
  const shown = students.items.filter(
    (s) =>
      !needle ||
      s.name.toLowerCase().includes(needle) ||
      s.email.toLowerCase().includes(needle) ||
      s.id === studentId,
  );

  return (
    <>
      <Header />
      <div className="mb-6 grid max-w-xl gap-3" data-demo="student">
        <div className="grid gap-1">
          <Label htmlFor="student-filter">Find a student</Label>
          <Input
            id="student-filter"
            placeholder="Name or e-mail"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
        <div className="grid gap-1">
          <Label htmlFor="student">Student</Label>
          <select
            id="student"
            className={SELECT}
            value={studentId}
            onChange={(e) => {
              setEnrolled(false);
              setStudentId(e.target.value);
            }}
          >
            <option value="">Choose a student</option>
            {shown.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.group}, {s.email})
              </option>
            ))}
          </select>
        </div>
      </div>
      {enrolled && (
        <Alert className="mb-4 max-w-xl">
          <AlertDescription>The student was enrolled.</AlertDescription>
        </Alert>
      )}
      {study.state === "loading" && <Skeleton className="h-40 w-full max-w-xl" />}
      {study.state === "error" && (
        <Alert variant="destructive" className="max-w-xl">
          <AlertTitle>Study not available</AlertTitle>
          <AlertDescription>
            curriculum-service did not answer. Choose the student again in a moment.
          </AlertDescription>
        </Alert>
      )}
      {study.state === "ready" && study.study === null && (
        <Card className="max-w-xl">
          <CardHeader>
            <CardTitle>No programme</CardTitle>
            <CardDescription>
              This student is in no study programme yet, so there is no course to enrol in.
            </CardDescription>
          </CardHeader>
        </Card>
      )}
      {study.state === "ready" && study.study !== null && (
        <StudyCard
          key={`${studentId}-${reload}`}
          session={session}
          studentId={studentId}
          study={study.study}
          onEnrolled={() => {
            setEnrolled(true);
            setReload((n) => n + 1);
          }}
        />
      )}
    </>
  );
}
