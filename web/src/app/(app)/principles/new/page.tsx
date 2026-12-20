import type { Metadata } from "next";

import { ShelfNewPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "새 원칙" };

export default function NewPrinciplePage() {
  return <ShelfNewPage kind="principle" />;
}
