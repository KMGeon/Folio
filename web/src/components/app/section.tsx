import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A titled card of a dashboard. */
export function Section({
  title,
  note,
  href,
  more,
  action,
  className,
  children,
}: {
  title: string;
  note?: string;
  href?: string;
  more?: string;
  /** A choice about how the card is drawn, at the top right. */
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className={cn("min-w-0 rounded-lg border border-line bg-surface px-4 py-3", className)}>
      <header className="flex min-h-5 items-center justify-between gap-3 pb-2">
        <h2 className="text-sm font-semibold">{title}</h2>
        {note ? <p className="min-w-0 flex-1 text-[12px] text-fg-muted">{note}</p> : null}
        {href ? (
          <Link href={href} className="shrink-0 rounded-sm text-[13px] text-fg-muted underline-offset-4 outline-none hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-fg">
            {more}
          </Link>
        ) : null}
        {action}
      </header>
      {children}
    </section>
  );
}

export function Quiet({ children }: { children: ReactNode }) {
  return <p className="py-2 text-[13px] text-fg-muted">{children}</p>;
}
