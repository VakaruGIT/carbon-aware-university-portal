import type { ReactNode } from "react";
import { NavLink } from "react-router";

import { Button } from "@/components/ui/button";
import type { DemoStep } from "@/lib/demo";
import type { NavItem } from "@/lib/pages";
import { cn } from "@/lib/utils";

import Brand from "./Brand";
import DemoTour from "./DemoTour";

interface Props {
  email: string;
  nav: NavItem[];
  /** Steps of Enter demo (src/pages/demo.ts); none: no demo button. */
  demo?: DemoStep[];
  onLogout: () => void;
  children: ReactNode;
}

/** The frame of every page after login: top bar with tabs, and a centered column of at most
 * 72 rem (docs/design-system.md -> Layout). */
export default function AppShell({ email, nav, demo = [], onLogout, children }: Props) {
  return (
    <div className="min-h-screen">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
          <Brand />
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-muted-foreground sm:inline">{email}</span>
            <DemoTour steps={demo} />
            <Button variant="outline" size="sm" onClick={onLogout}>
              Log out
            </Button>
          </div>
        </div>
        {nav.length > 1 && (
          <nav aria-label="Pages" className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4">
            {nav.map((item) => (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) =>
                  cn(
                    "border-b-2 border-transparent px-3 py-2 text-sm font-medium whitespace-nowrap text-muted-foreground hover:text-foreground",
                    isActive && "border-primary text-primary",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        )}
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
    </div>
  );
}
