import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import { HomeView } from "@/components/home/home-view";

export const metadata: Metadata = { title: "홈" };

/** The home reads its search words from the address, so it renders under Suspense. */
export default function HomePage() {
  return (
    <Suspense
      fallback={
        <>
          <PageHeader title="홈" />
          <LoadingState />
        </>
      }
    >
      <HomeView />
    </Suspense>
  );
}
