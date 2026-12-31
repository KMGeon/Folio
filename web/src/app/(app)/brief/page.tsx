import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import { BriefFromAddress } from "@/components/memory/brief-view";

export const metadata: Metadata = { title: "브리프" };

/** The picked scope is in the address, so the screen renders under Suspense. */
export default function BriefPage() {
  return (
    <Suspense
      fallback={
        <>
          <PageHeader title="브리프" />
          <LoadingState />
        </>
      }
    >
      <BriefFromAddress />
    </Suspense>
  );
}
