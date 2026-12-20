import type { Metadata } from "next";

import { AdminOnly } from "@/components/app/admin-only";
import { UsageView } from "@/components/memory/usage-view";

export const metadata: Metadata = { title: "사용량" };

export default function UsagePage() {
  return (
    <AdminOnly>
      <UsageView />
    </AdminOnly>
  );
}
