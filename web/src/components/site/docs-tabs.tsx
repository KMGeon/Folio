"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { WRAP } from "@/components/landing/parts";
import { DOC_TABS, locateDoc, tabLinks } from "@/lib/site/docs";
import { cn } from "@/lib/utils";

import { DocsSearch } from "./docs-search";

/** The docs' second bar, under the site header: one tab per part of the docs, and the search. */
export function DocsTabs() {
  const pathname = usePathname();
  const active = locateDoc(pathname)?.tab;
  const row = useRef<HTMLUListElement>(null);

  // On a phone the row is wider than the screen: bring the current tab into view.
  useEffect(() => {
    const list = row.current;
    const current = list?.querySelector<HTMLElement>("[aria-current]");
    if (list && current) list.scrollLeft = current.offsetLeft - (list.clientWidth - current.offsetWidth) / 2;
  }, [pathname]);

  return (
    <div className="sticky top-[58px] md:top-[66px] z-10 border-b-2 border-[#1f4e49] bg-[#12343a]">
      <div className={cn(WRAP, "flex h-12 items-center gap-4")}>
      <nav aria-label="문서 갈래" className="min-w-0 flex-1 self-stretch">
        <ul ref={row} className="relative flex h-full gap-5 overflow-x-auto [scrollbar-width:none] lg:gap-7">
          {DOC_TABS.map((tab) => (
            <li key={tab.key} className="shrink-0">
              <Link
                href={tabLinks(tab)[0].href}
                aria-current={tab === active ? "true" : undefined}
                className={cn(
                  "flex h-full items-center border-b-4 pt-1 text-lg outline-none focus-visible:bg-raised",
                  tab === active ? "border-olive font-bold text-fg" : "border-transparent text-fg-muted hover:text-fg",
                )}
              >
                {tab.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <DocsSearch />
      </div>
    </div>
  );
}
