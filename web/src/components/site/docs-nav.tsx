"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { DOC_GROUPS, DOC_LINKS } from "@/lib/site/docs";
import { cn } from "@/lib/utils";

/** The docs' side list from 1024px; below that, a folded list above the page. */
export function DocsNav() {
  const pathname = usePathname();
  const here = DOC_LINKS.find((d) => d.href === pathname);
  return (
    <>
      {/* The key folds the list again once another page is on show. */}
      <details key={pathname} className="border-b border-line py-3 lg:hidden">
        <summary className="cursor-pointer text-base font-medium">문서 목록{here ? ` · ${here.label}` : ""}</summary>
        <div className="pt-3">
          <Groups pathname={pathname} />
        </div>
      </details>
      <div className="sticky top-14 hidden max-h-[calc(100dvh-56px)] overflow-y-auto py-10 lg:block">
        <Groups pathname={pathname} />
      </div>
    </>
  );
}

function Groups({ pathname }: { pathname: string }) {
  return (
    <nav aria-label="문서" className="flex flex-col gap-5">
      {DOC_GROUPS.map((group) => (
        <div key={group.title}>
          <p className="px-3 pb-1 text-sm font-bold">{group.title}</p>
          <ul>
            {group.items.map((item) => {
              const active = item.href === pathname;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex h-[31px] items-center rounded-sm px-3 text-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-fg",
                      active ? "bg-raised font-bold text-fg" : "text-fg-muted hover:bg-raised hover:text-fg",
                    )}
                  >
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
