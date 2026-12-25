import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * The first row of every screen inside the app shell: one line about it and its controls. The top
 * bar already names the screen, so the heading is for screen readers only, unless it says something
 * the bar does not (`showTitle`: a page's own title, today's date).
 */
export function PageHeader({
  title,
  showTitle = false,
  description,
  actions,
}: {
  title: string;
  showTitle?: boolean;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  const hasRow = showTitle || description || actions;
  return (
    <header className={cn("flex flex-wrap items-center justify-between gap-x-4 gap-y-2", hasRow && "mb-3 min-h-8")}>
      <div className="flex min-w-0 flex-col gap-0.5">
        <Heading level={1} className={showTitle ? undefined : "sr-only"}>
          {title}
        </Heading>
        {description ? (
          <Text as="p" color="secondary">
            {description}
          </Text>
        ) : null}
      </div>
      {actions ? <div className="ml-auto flex items-center gap-2">{actions}</div> : null}
    </header>
  );
}
