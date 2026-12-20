import type { Metadata } from "next";

import { ShelfEditPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "책 고치기" };

export default function EditBookPage({ params }: PageProps<"/books/[id]/edit">) {
  return <ShelfEditPage kind="book" params={params} />;
}
