import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { LoadingState } from "@/components/app/states";
import { InboxView } from "@/components/inbox/inbox-view";
import { inboxSignalUrl } from "@/lib/runtime-config";

export const metadata: Metadata = { title: "우편함" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingState />}>
      <Inbox />
    </Suspense>
  );
}

/** Reads the deployment's inbox signal address at request time, not at build time. */
async function Inbox() {
  await connection();
  return <InboxView signalUrl={inboxSignalUrl()} />;
}
