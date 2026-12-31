import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * The parts of one screen, each with an address of its own, over a line. For parts that answer
 * different questions; for the same thing drawn another way use `Segmented`.
 */
export function ViewTabs({ label, tabs, actions }: { label: string; tabs: { href: string; label: string; isCurrent: boolean }[]; actions?: ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 border-b border-line">
      <nav aria-label={label} className="-mb-px flex gap-6">
        {tabs.map((t) => (
          <Link
            key={t.href}
            href={t.href}
            scroll={false}
            aria-current={t.isCurrent ? "page" : undefined}
            className={cn(
              "rounded-sm border-b-3 py-2 text-base whitespace-nowrap outline-none focus-visible:ring-2 focus-visible:ring-fg",
              t.isCurrent ? "border-olive font-semibold text-fg" : "border-transparent text-fg-muted hover:text-fg",
            )}
          >
            {t.label}
          </Link>
        ))}
      </nav>
      {actions ? <div className="ml-auto py-1.5">{actions}</div> : null}
    </div>
  );
}
