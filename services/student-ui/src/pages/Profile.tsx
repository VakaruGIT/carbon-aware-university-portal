import { ApiError } from "@/auth/api";
import { Card, CardContent } from "@/components/ui/card";
import type { PageProps } from "@/lib/pages";

import { type Overview, overview, useStudentData } from "./data";
import { NotReady, PageTitle } from "./states";

interface Student {
  name: string;
  email: string;
  group: string;
}

async function loadProfile(api: PageProps["session"], studentId: string) {
  const [student, study] = await Promise.all([
    api.getJson<Student>(`/api/people/students/${studentId}`),
    // Without a programme enrolment the profile still shows; only the study part is empty.
    overview(api, studentId).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 404 && error.type === "not_found") {
        return null;
      }
      throw error;
    }),
  ]);
  return { student, study: study as Overview | null };
}

/** Name, e-mail, group, programme and semester number; read only (decision 035). */
export default function Profile(props: PageProps) {
  const [result, retry] = useStudentData(props, (id) => loadProfile(props.session, id));
  if (result.state !== "ready") {
    return (
      <>
        <PageTitle title="Profile" />
        <NotReady result={result} what="Your profile" retry={retry} />
      </>
    );
  }
  const { student, study } = result.data;
  const rows: [string, string][] = [
    ["Name", student.name],
    ["E-mail", student.email],
    ["Group", student.group],
    ["Programme", study ? `${study.programme.name} (${study.programme.code})` : "Not enrolled yet"],
    ["Semester", study ? String(study.semester_number) : "—"],
  ];

  return (
    <>
      <PageTitle title="Profile" />
      <Card className="max-w-xl">
        <CardContent>
          <dl className="grid grid-cols-[8rem_1fr] gap-x-4 gap-y-3 text-sm">
            {rows.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
    </>
  );
}
