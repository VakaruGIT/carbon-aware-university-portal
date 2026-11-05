import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { PageProps } from "@/lib/pages";

import { loadWeek, shortDay, useStudentData } from "./data";
import { NotReady, PageTitle } from "./states";

/** The student's courses this semester, with ECTS, teacher and weekly sessions (decision 035). */
export default function Courses(props: PageProps) {
  const [result, retry] = useStudentData(props, (id) => loadWeek(props.session, id));
  if (result.state !== "ready") {
    return (
      <>
        <PageTitle title="My courses" />
        <NotReady result={result} what="Your courses" retry={retry} />
      </>
    );
  }
  const { overview, lessons, teacherOf } = result.data;
  const total = overview.courses.reduce((sum, c) => sum + c.subject.ects, 0);

  return (
    <>
      <PageTitle title="My courses">
        {overview.programme.name} ({overview.programme.code}), semester {overview.semester_number} ·{" "}
        {overview.semester?.name ?? "No semester"}
      </PageTitle>
      {overview.courses.length === 0 ? (
        <p className="text-muted-foreground">No courses this semester.</p>
      ) : (
        <div className="rounded-xl border bg-card p-2 shadow-sm">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Subject</TableHead>
                <TableHead className="text-right">ECTS</TableHead>
                <TableHead>Teacher</TableHead>
                <TableHead>Sessions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {overview.courses.map((course) => (
                <TableRow key={course.id}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {course.subject.code}
                  </TableCell>
                  <TableCell className="font-medium">{course.subject.name}</TableCell>
                  <TableCell className="text-right">{course.subject.ects}</TableCell>
                  <TableCell>{teacherOf[course.id]}</TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1">
                      {lessons
                        .filter((l) => l.courseId === course.id)
                        .map((l) => (
                          <Badge key={l.weekday + l.start} variant="secondary">
                            {shortDay(l.weekday)} {l.start}
                          </Badge>
                        ))}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
            <TableFooter>
              <TableRow>
                <TableCell colSpan={2}>Total</TableCell>
                <TableCell className="text-right">{total}</TableCell>
                <TableCell colSpan={2}>ECTS this semester</TableCell>
              </TableRow>
            </TableFooter>
          </Table>
        </div>
      )}
    </>
  );
}
