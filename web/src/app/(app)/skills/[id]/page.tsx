import type { Metadata } from "next";

import { ShelfDocPage } from "@/components/library/shelf-pages";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "스킬" };

export default function SkillPage({ params }: PageProps<"/skills/[id]">) {
  return <ShelfDocPage kind="skill" params={params} />;
}
