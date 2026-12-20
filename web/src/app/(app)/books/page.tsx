import type { Metadata } from "next";

import { ShelfListPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "책" };

export default function BooksPage() {
  return <ShelfListPage kind="book" />;
}
