import type { Metadata } from "next";

import { AdminOnly } from "@/components/app/admin-only";
import { SettingsView } from "@/components/settings/settings-view";

export const metadata: Metadata = { title: "설정" };

export default function SettingsPage() {
  return (
    <AdminOnly>
      {/* Forms and text keep a readable width, left-aligned. */}
      <div className="max-w-[960px]">
        <SettingsView />
      </div>
    </AdminOnly>
  );
}
