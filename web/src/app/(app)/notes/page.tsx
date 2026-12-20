import type { Metadata } from "next";

import { ShelfListPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "메모" };

export default function NotesPage() {
  return <ShelfListPage kind="note" />;
}
