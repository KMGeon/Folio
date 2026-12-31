import type { ReactNode } from "react";

import { errorMessage } from "@/components/app/states";
import { ClaudeMark, GeminiMark, OpenAiMark } from "@/components/start/brand-marks";
import type { AiProvider, AiSettings, ProviderId } from "@/lib/api/ai";

/** People look for the model's name, not the company's. Any other company shows its own label. */
const LOOK: Partial<Record<ProviderId, { name: string; icon: ReactNode }>> = {
  openai: { name: "OpenAI", icon: <OpenAiMark /> },
  gemini: { name: "Gemini", icon: <GeminiMark /> },
  anthropic: { name: "Claude", icon: <ClaudeMark /> },
};
const ORDER: ProviderId[] = ["openai", "gemini", "anthropic", "voyage"];

export const nameOf = (p: AiProvider) => LOOK[p.id]?.name ?? p.label;
export const iconOf = (p: AiProvider) => LOOK[p.id]?.icon;
export const inOrder = (providers: AiProvider[]) => [...providers].sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));

/** What to know before giving this company's key. */
export const KEY_NOTE: Partial<Record<ProviderId, string>> = {
  gemini: "무료 등급의 키로 보낸 글은 Google이 제품 개선에 씁니다. 결제를 켠 키를 권합니다.",
  anthropic: "Claude 구독이 아니라 Anthropic API 키입니다. 요금도 따로 냅니다.",
};

/** Long enough to be a key at all; the company itself says whether it is right. */
export const isKey = (value: string) => value.trim().length >= 8;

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
