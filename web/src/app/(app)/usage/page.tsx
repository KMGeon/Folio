import type { Metadata } from "next";
import { Suspense } from "react";

import { AdminOnly } from "@/components/app/admin-only";
import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import { UsageView } from "@/components/usage/usage-view";

export const metadata: Metadata = { title: "사용량" };

/** The screen reads its tab from the address, so it renders under Suspense. */
export default function UsagePage() {
  return (
    <AdminOnly>
      <Suspense
        fallback={
          <>
            <PageHeader title="사용량" />
            <LoadingState />
          </>
        }
      >
        <UsageView />
      </Suspense>
    </AdminOnly>
  );
}
