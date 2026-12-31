import type { Metadata } from "next";
import { Suspense } from "react";

import { AdminOnly } from "@/components/app/admin-only";
import { LoadingState } from "@/components/app/states";

import { DreamScreen } from "./dream-screen";

export const metadata: Metadata = { title: "드림" };

/** The screen reads its list from the address, so it renders under Suspense. */
export default function DreamPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <AdminOnly>
        <DreamScreen />
      </AdminOnly>
    </Suspense>
  );
}
