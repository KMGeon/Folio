import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

const ICON = { info: Info, warning: TriangleAlert, destructive: CircleAlert } as const;

/** One thing to know about this screen, over the rest of it. Give an error `isAlert`: it is then read out at once. */
export function Notice({
  tone,
  title,
  description,
  action,
  isAlert = false,
}: {
  tone: keyof typeof ICON;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  isAlert?: boolean;
}) {
  const Icon = ICON[tone];
  return (
    <Alert variant={tone} role={isAlert ? "alert" : undefined} className="px-4 py-2.5">
      <Icon aria-hidden />
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-60">
          <AlertTitle className="font-semibold">{title}</AlertTitle>
          {description ? <AlertDescription>{description}</AlertDescription> : null}
        </div>
        {action}
      </div>
    </Alert>
  );
}
