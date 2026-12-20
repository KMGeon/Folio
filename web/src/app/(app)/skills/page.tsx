import type { Metadata } from "next";

import { ShelfListPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "스킬" };

export default function SkillsPage() {
  return <ShelfListPage kind="skill" />;
}
