import type { Metadata } from "next";

import { ShelfListPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "지침" };

export default function GuidesPage() {
  return <ShelfListPage kind="guide" />;
}
