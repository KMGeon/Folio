import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * A titled part of a dashboard, standing on the page itself: space and its title set it apart, not a
 * box. Only the chart gets a surface (metric-panel.tsx), so the eye knows where to go first.
 */
export function Section({
  title,
  note,
  href,
  more,
  className,
  children,
}: {
  title: string;
  note?: string;
  href?: string;
  more?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className={cn("min-w-0", className)}>
      <header className="flex items-baseline justify-between gap-3 pb-2">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {note ? <p className="min-w-0 flex-1 text-[12px] text-fg-muted">{note}</p> : null}
        {href ? (
          <Link href={href} className="shrink-0 rounded-sm text-[13px] text-fg-muted underline-offset-4 outline-none hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-fg">
            {more}
          </Link>
        ) : null}
      </header>
      {children}
    </section>
  );
}

export function Quiet({ children }: { children: ReactNode }) {
  return <p className="py-2 text-[13px] text-fg-muted">{children}</p>;
}
