import type { Metadata } from "next";

import { ShelfDocPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "메모" };

export default function NotePage({ params }: PageProps<"/notes/[id]">) {
  return <ShelfDocPage kind="note" params={params} />;
}
