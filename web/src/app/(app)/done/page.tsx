import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import { DoneView } from "@/components/worklog/done-view";

export const metadata: Metadata = { title: "한 일" };

/** The screen reads its day from the address, so it renders under Suspense. */
export default function DonePage() {
  return (
    <Suspense
      fallback={
        <>
          <PageHeader title="한 일" />
          <LoadingState />
        </>
      }
    >
      <DoneView />
    </Suspense>
  );
}
