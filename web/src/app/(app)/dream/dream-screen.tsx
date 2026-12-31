"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { DREAM_TABS, DreamView } from "@/components/memory/dream/dream-view";

/** DreamView with its list in the address (`?tab=`), so a link can open one: the home screen's leads to the waiting cards. */
export function DreamScreen() {
  const router = useRouter();
  const pathname = usePathname();
  const asked = useSearchParams().get("tab");
  const tab = DREAM_TABS.find((t) => t === asked) ?? "pages";
  return <DreamView tab={tab} onTab={(t) => router.replace(t === "pages" ? pathname : `${pathname}?tab=${t}`, { scroll: false })} />;
}
