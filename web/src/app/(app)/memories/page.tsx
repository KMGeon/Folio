import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";

import { MemoriesScreen } from "./memories-screen";

export const metadata: Metadata = { title: "기억" };

/** The screen reads the question from the address, so it renders under Suspense. */
export default function MemoriesPage() {
  return (
    <Suspense
      fallback={
        <>
          <PageHeader title="기억" />
          <LoadingState />
        </>
      }
    >
      <MemoriesScreen />
    </Suspense>
  );
}
