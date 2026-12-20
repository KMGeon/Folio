import type { Metadata } from "next";

import { PagesView } from "@/components/memory/pages-view";

export const metadata: Metadata = { title: "페이지" };

export default function PagesPage() {
  return <PagesView />;
}
