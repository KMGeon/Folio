import type { Metadata } from "next";

import { ShelfNewPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "새 메모" };

export default function NewNotePage() {
  return <ShelfNewPage kind="note" />;
}
