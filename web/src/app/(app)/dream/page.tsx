import type { Metadata } from "next";

import { AdminOnly } from "@/components/app/admin-only";
import { CardsView } from "@/components/memory/cards-view";

export const metadata: Metadata = { title: "드림" };

export default function DreamPage() {
  return (
    <AdminOnly>
      <div className="max-w-[1100px]">
        <CardsView />
      </div>
    </AdminOnly>
  );
}
