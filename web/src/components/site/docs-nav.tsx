"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { docIcon } from "@/lib/site/doc-icons";
import { DOC_TABS, locateDoc, type DocTab } from "@/lib/site/docs";
import { cn } from "@/lib/utils";

/** The current tab's pages: a side list from 1024px; below that, a folded list above the page. */
export function DocsNav() {
  const pathname = usePathname();
  const here = locateDoc(pathname);
  const tab = here?.tab ?? DOC_TABS[0];
  return (
    <>
      {/* The key folds the list again once another page is on show. */}
      <details key={pathname} className="border-b-2 border-line py-3 lg:hidden">
        <summary className="pixel-focus cursor-pointer text-lg font-semibold">
          {here ? `${here.group.title} · ${here.link.label}` : "문서 목록"}
        </summary>
        <div className="pt-3">
          <Groups tab={tab} pathname={pathname} />
        </div>
      </details>
      <div className="hidden border-r-2 border-line lg:block">
        <div className="sticky top-[116px] max-h-[calc(100dvh-116px)] overflow-y-auto py-10 pr-4">
          <Groups tab={tab} pathname={pathname} />
        </div>
      </div>
    </>
  );
}

function Groups({ tab, pathname }: { tab: DocTab; pathname: string }) {
  return (
    <nav aria-label={`${tab.label} 문서`} className="flex flex-col gap-6">
      {tab.groups.map((group) => (
        <div key={group.title}>
          <p className="px-3 pb-2 font-pixel text-[18px] leading-6 font-bold">{group.title}</p>
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => {
              const active = item.href === pathname;
              const Icon = docIcon(item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "pixel-focus flex min-h-[38px] items-center gap-2.5 px-3 py-1.5 text-base focus-visible:-outline-offset-2",
                      active ? "bg-moss font-bold text-fg shadow-[inset_0_0_0_2px_#82dc28]" : "text-fg-muted hover:bg-raised hover:text-fg",
                    )}
                  >
                    <Icon aria-hidden className={cn("size-4 shrink-0", active && "text-brand")} />
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
