import type { Metadata } from "next";

import { BriefView } from "@/components/memory/brief-view";

export const metadata: Metadata = { title: "브리프" };

export default function BriefPage() {
  return (
    <div className="max-w-[960px]">
      <BriefView />
    </div>
  );
}
