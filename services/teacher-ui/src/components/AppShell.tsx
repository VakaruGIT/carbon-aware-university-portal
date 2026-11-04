import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";

import Brand from "./Brand";

interface Props {
  email: string;
  onLogout: () => void;
  children: ReactNode;
}

/** The frame of every page after login: top bar and a centered column of at most 72 rem. */
export default function AppShell({ email, onLogout, children }: Props) {
  return (
    <div className="min-h-screen">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
          <Brand />
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-muted-foreground sm:inline">{email}</span>
            <Button variant="outline" size="sm" onClick={onLogout}>
              Log out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
    </div>
  );
}
