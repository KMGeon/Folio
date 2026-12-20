import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/app/states";
import { TokensView } from "@/components/tokens/token-list";

export const metadata: Metadata = { title: "토큰" };

export default function TokensPage() {
  // `useSearchParams` (for `?new=1`) needs a Suspense boundary.
  return (
    <Suspense fallback={<LoadingState />}>
      <TokensView />
    </Suspense>
  );
}
