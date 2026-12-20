import type { Metadata } from "next";

import { AdminOnly } from "@/components/app/admin-only";
import { JobsView } from "@/components/jobs/jobs-view";

export const metadata: Metadata = { title: "예약 작업" };

export default function Page() {
  return (
    <AdminOnly>
      <JobsView />
    </AdminOnly>
  );
}
