import type { Metadata } from "next";

import { ShelfEditPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "원칙 고치기" };

export default function EditPrinciplePage({ params }: PageProps<"/principles/[id]/edit">) {
  return <ShelfEditPage kind="principle" params={params} />;
}
