import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A titled card. Every card with a title is this one, so titles and paddings are the same on every screen. */
export function Section({
  title,
  note,
  href,
  more,
  action,
  isFlush = false,
  className,
  children,
}: {
  title: string;
  note?: ReactNode;
  href?: string;
  more?: string;
  /** Buttons or a choice about how the card is drawn, at the top right. */
  action?: ReactNode;
  /** The content runs to the card's edges and brings its own padding. */
  isFlush?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={title}
      className={cn("min-w-0 rounded-lg border border-line bg-surface px-4 py-3", className)}
    >
      <header className="flex min-h-7 flex-wrap items-center justify-between gap-x-3 gap-y-1 pb-2">
        <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3">
          <h2 className="text-base font-semibold">{title}</h2>
          {note ? <p className="min-w-0 text-[12px] text-fg-muted">{note}</p> : null}
        </div>
        {href ? (
          <Link href={href} className="shrink-0 rounded-sm text-[13px] text-fg-muted underline-offset-4 outline-none hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-fg">
            {more}
          </Link>
        ) : null}
        {action}
      </header>
      {isFlush ? <div className="-mx-4 -mb-3 overflow-hidden rounded-b-lg">{children}</div> : children}
    </section>
  );
}

export function Quiet({ children }: { children: ReactNode }) {
  return <p className="py-2 text-[13px] text-fg-muted">{children}</p>;
}
