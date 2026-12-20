import type { Metadata } from "next";

import { ShelfNewPage } from "@/components/library/shelf-pages";

export const metadata: Metadata = { title: "새 스킬" };

export default function NewSkillPage() {
  return <ShelfNewPage kind="skill" />;
}
