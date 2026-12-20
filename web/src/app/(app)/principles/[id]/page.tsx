import type { Metadata } from "next";

import { ShelfDocPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "원칙" };

export default function PrinciplePage({ params }: PageProps<"/principles/[id]">) {
  return <ShelfDocPage kind="principle" params={params} />;
}
