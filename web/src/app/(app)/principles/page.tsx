import type { Metadata } from "next";

import { ShelfListPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "원칙" };

export default function PrinciplesPage() {
  return <ShelfListPage kind="principle" />;
}
