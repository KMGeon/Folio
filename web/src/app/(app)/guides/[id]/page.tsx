import type { Metadata } from "next";

import { ShelfDocPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "지침" };

export default function GuidePage({ params }: PageProps<"/guides/[id]">) {
  return <ShelfDocPage kind="guide" params={params} />;
}
