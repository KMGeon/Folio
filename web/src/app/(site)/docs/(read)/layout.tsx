import type { ReactNode } from "react";

import { WRAP } from "@/components/landing/parts";
import { DocsNav } from "@/components/site/docs-nav";
import { cn } from "@/lib/utils";

/** One doc, beside the list of its neighbours. The front page of the docs (/docs) has no list. */
export default function ReadLayout({ children }: { children: ReactNode }) {
  return (
    <div className={cn(WRAP, "lg:grid lg:grid-cols-[232px_minmax(0,1fr)] lg:gap-12")}>
      <DocsNav />
      <div className="min-w-0 pt-8 lg:pt-12">{children}</div>
    </div>
  );
}
