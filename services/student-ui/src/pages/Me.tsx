import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

import type { Me as User } from "../auth/types";
import AppShell from "../components/AppShell";
import { PORTAL } from "../portal";

interface Props {
  user: User;
  onLogout: () => void;
}

export default function Me({ user, onLogout }: Props) {
  return (
    <AppShell email={user.email} onLogout={onLogout}>
      <h1 className="mb-6 text-2xl font-semibold">{PORTAL.title}</h1>
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>Welcome</CardTitle>
          <CardDescription>More pages of the portal come here.</CardDescription>
        </CardHeader>
        <CardContent>
          <p>
            Logged in as <strong>{user.role}</strong>
          </p>
        </CardContent>
      </Card>
    </AppShell>
  );
}
