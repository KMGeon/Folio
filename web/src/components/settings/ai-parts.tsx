import { KeyRound } from "lucide-react";
import type { ReactNode } from "react";

import { Segmented } from "@/components/app/segmented";
import { TextField } from "@/components/app/text-field";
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
export const inOrder = (providers: AiProvider[]) => [...providers].sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));
const iconOf = (p: AiProvider) => LOOK[p.id]?.icon ?? <KeyRound aria-hidden className="size-4 shrink-0 text-fg-muted" />;

/** What to know before giving this company's key. */
const KEY_NOTE: Partial<Record<ProviderId, string>> = {
  gemini: "무료 등급의 키로 보낸 글은 Google이 제품 개선에 씁니다. 결제를 켠 키를 권합니다.",
  anthropic: "Claude 구독이 아니라 Anthropic API 키입니다. 요금도 따로 냅니다.",
};

/** Long enough to be a key at all; the company itself says whether it is right. */
export const isKey = (value: string) => value.trim().length >= 8;

/** Whether this company has a key that works. */
export const hasKey = (ai: AiSettings, id: string) => ai.providers.some((p) => p.id === id && p.key && !p.key.broken);

/** The company answers, but does no work until a person puts something right: the balance, or the key. */
export const refuses = (p: AiProvider) => p.status?.state === "no_credit" || p.status?.state === "key_refused";

export function CompanyName({ provider, className }: { provider: AiProvider; className?: string }) {
  return (
    <span className="inline-flex items-center gap-2 align-middle">
      {iconOf(provider)}
      <span className={className}>{nameOf(provider)}</span>
    </span>
  );
}

export function CompanyPicker({
  companies,
  value,
  onChange,
}: {
  companies: AiProvider[];
  value: ProviderId | "";
  onChange: (value: ProviderId) => void;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span aria-hidden className="text-sm leading-none font-medium">
        회사
      </span>
      <Segmented
        label="회사"
        size="default"
        value={value}
        onChange={(next) => next && onChange(next)}
        options={companies.map((p) => ({ value: p.id, label: nameOf(p), icon: iconOf(p) }))}
      />
    </div>
  );
}

/** The box for a company's key, or why there is none. */
export function KeyField({
  ai,
  provider,
  value,
  onChange,
  description = KEY_NOTE[provider.id],
}: {
  ai: AiSettings;
  provider: AiProvider;
  value: string;
  onChange: (value: string) => void;
  description?: string;
}) {
  if (!ai.can_save_keys) {
    return (
      <p className="text-sm text-fg-muted">
        {nameOf(provider)} 키가 없습니다. 서버에 MEMORY_SECRET_KEY가 없어 여기서는 키를 저장할 수 없습니다. 이 값을 넣거나 키를 환경
        변수로 주세요.
      </p>
    );
  }
  return (
    <TextField
      label={`${nameOf(provider)} API 키`}
      type="password"
      autoComplete="off"
      value={value}
      onChange={onChange}
      description={description}
    />
  );
}
