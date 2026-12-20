import type { Metadata } from "next";

import { ShelfDocPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "책" };

export default function BookPage({ params }: PageProps<"/books/[id]">) {
  return <ShelfDocPage kind="book" params={params} />;
}
