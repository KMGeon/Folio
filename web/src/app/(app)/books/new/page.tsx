import type { Metadata } from "next";

import { ShelfNewPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "새 책" };

export default function NewBookPage() {
  return <ShelfNewPage kind="book" />;
}
