import type { TokenScope } from "@/lib/api/types";

/** An ordinary token: reads and writes memories. */
export const MEMORY_SCOPES: TokenScope[] = ["memory"];
/** A token for scheduled jobs: it reports their runs and can do nothing else. Admins only. */
export const JOB_REPORT_SCOPES: TokenScope[] = ["jobs:report"];

const SCOPE_LABELS: Record<TokenScope, string> = {
  memory: "기억",
  "jobs:report": "작업 보고",
};

/** Korean name of a token scope; a scope this screen does not know is shown as is. */
export function scopeLabel(scope: string): string {
  return Object.hasOwn(SCOPE_LABELS, scope) ? SCOPE_LABELS[scope as TokenScope] : scope;
}
