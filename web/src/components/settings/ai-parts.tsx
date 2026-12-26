import { errorMessage } from "@/components/app/states";
import type { AiSettings } from "@/lib/api/ai";

/** Whether this company has a key that works. */
export const hasKey = (ai: AiSettings, id: string) => ai.providers.some((p) => p.id === id && p.key && !p.key.broken);

export function Failure({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-danger">
      {errorMessage(error)}
    </p>
  );
}
