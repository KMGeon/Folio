import type { Metadata } from "next";

import { ShelfNewPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "새 지침" };

export default function NewGuidePage() {
  return <ShelfNewPage kind="guide" />;
}
