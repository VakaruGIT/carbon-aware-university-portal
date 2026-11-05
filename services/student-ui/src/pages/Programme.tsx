import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { PageProps } from "@/lib/pages";
import { cn } from "@/lib/utils";

import { type Overview, type Subject, overview, useStudentData } from "./data";
import { NotReady, PageTitle } from "./states";

async function loadProgramme(api: PageProps["session"], studentId: string) {
  const data: Overview = await overview(api, studentId);
  const subjects = await api.getJson<{ items: Subject[] }>(
    `/api/curriculum/subjects?programme_id=${data.programme.id}&limit=200`,
  );
  return { overview: data, subjects: subjects.items };
}

/** The whole curriculum of the student's programme, current semester number marked. */
export default function Programme(props: PageProps) {
  const [result, retry] = useStudentData(props, (id) => loadProgramme(props.session, id));
  if (result.state !== "ready") {
    return (
      <>
        <PageTitle title="My programme" />
        <NotReady result={result} what="Your programme" retry={retry} />
      </>
    );
  }
  const { overview: data, subjects } = result.data;
  const { programme } = data;
  const numbers = Array.from({ length: programme.semesters }, (_, i) => i + 1);

  return (
    <>
      <PageTitle title="My programme">
        {programme.name} ({programme.code}) ·{" "}
        {programme.degree === "master" ? "Master" : "Bachelor"}, {programme.semesters} semesters,{" "}
        {programme.ects_total} ECTS
      </PageTitle>
      <div className="grid gap-4 md:grid-cols-2">
        {numbers.map((number) => {
          const current = number === data.semester_number;
          const own = subjects.filter((s) => s.semester_number === number);
          return (
            <Card
              key={number}
              aria-current={current ? "step" : undefined}
              className={cn(current && "border-primary ring-1 ring-primary")}
            >
              <CardHeader className="flex items-center justify-between">
                <CardTitle>Semester {number}</CardTitle>
                {current && <Badge>Current</Badge>}
              </CardHeader>
              <CardContent>
                <ul className="grid gap-1.5 text-sm">
                  {own.map((s) => (
                    <li key={s.id} className="flex items-baseline justify-between gap-3">
                      <span>
                        <span className="text-muted-foreground">{s.code}</span> {s.name}
                      </span>
                      <span className="whitespace-nowrap text-muted-foreground">{s.ects} ECTS</span>
                    </li>
                  ))}
                  {own.length === 0 && <li className="text-muted-foreground">No subjects</li>}
                </ul>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </>
  );
}
