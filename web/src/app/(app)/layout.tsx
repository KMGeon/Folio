import type { ReactNode } from "react";

import { AppShell } from "@/components/app/app-shell";

/** Signed-in area. The proxy has already sent visitors without a session to /login. */
export default function AppLayout({ children }: { children: ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
