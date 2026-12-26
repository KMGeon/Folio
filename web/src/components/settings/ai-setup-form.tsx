"use client";

import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { notify } from "@/components/app/notify";
import { Segmented } from "@/components/app/segmented";
import { TextField } from "@/components/app/text-field";
import { ClaudeMark, GeminiMark, OpenAiMark } from "@/components/start/brand-marks";
import { saveSetup, useSaveAi, type AiProvider, type AiSettings as Ai, type ProviderId } from "@/lib/api/ai";

import { Failure, hasKey } from "./ai-parts";

/** People look for the model's name, not the company's. Any other company shows its own label. */
const NAME: Partial<Record<ProviderId, { label: string; icon: ReactNode }>> = {
  openai: { label: "OpenAI", icon: <OpenAiMark /> },
  gemini: { label: "Gemini", icon: <GeminiMark /> },
  anthropic: { label: "Claude", icon: <ClaudeMark /> },
};
const ORDER: ProviderId[] = ["openai", "gemini", "anthropic"];
const nameOf = (p: AiProvider) => NAME[p.id]?.label ?? p.label;

const KEY_MIN = 8;

/**
 * Pick a company, give its key, and tidying and search both work. A company without a search model
 * (Claude) asks for the Voyage key too. A search model already in use is never changed from here:
 * that would send every memory out again.
 */
export function AiSetupForm({ ai }: { ai: Ai }) {
  const companies = ai.providers.filter((p) => p.preset).sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));
  const current = ai.llm && ai.llm.provider === ai.llm.dream_provider ? ai.llm.provider : "";
  const [picked, setPicked] = useState<ProviderId | "">(ai.llm ? current : companies[0].id);
  const [key, setKey] = useState("");
  const [voyageKey, setVoyageKey] = useState("");
  const save = useSaveAi(async (body: Parameters<typeof saveSetup>[0]) => {
    const now = await saveSetup(body);
    notify.success("AI 설정을 저장했습니다");
    return now;
  });

  const company = companies.find((p) => p.id === picked);
  const needsKey = company !== undefined && !hasKey(ai, company.id);
  const searches = ai.switching ?? ai.embed;
  const voyageMissing = !hasKey(ai, "voyage");
  const needsVoyage = voyageMissing && !searches && company?.preset?.embed_provider === "voyage";

  const typed = (value: string) => value.trim().length >= KEY_MIN;
  const changes = picked !== current || !searches || typed(key) || typed(voyageKey);
  const ready =
    company !== undefined &&
    changes &&
    (!needsKey || typed(key)) &&
    (typed(voyageKey) || (!needsVoyage && voyageKey.trim() === ""));

  return (
    <form
      aria-label="AI 회사"
      className="mt-4 flex max-w-md flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!ready || save.isPending) return;
        save.mutate({ provider: company.id, key: needsKey ? key.trim() : null, voyage_key: voyageKey.trim() || null });
      }}
    >
      <Segmented
        label="AI 회사 고르기"
        size="default"
        value={picked}
        onChange={(next) => {
          setPicked(next);
          setKey("");
          save.reset();
        }}
        options={companies.map((p) => ({ value: p.id, label: nameOf(p), icon: NAME[p.id]?.icon }))}
      />
      {company ? null : <p className="text-sm text-fg-muted">지금은 두 회사에 나눠 맡기고 있습니다. 하나로 바꾸려면 고르세요.</p>}

      {company && needsKey && ai.can_save_keys ? (
        <TextField
          label={`${nameOf(company)} API 키`}
          type="password"
          autoComplete="off"
          value={key}
          onChange={setKey}
          description={KEY_NOTE[company.id]}
        />
      ) : null}
      {company && voyageMissing && ai.can_save_keys ? (
        <TextField
          label={needsVoyage ? "Voyage API 키" : "Voyage API 키 (선택)"}
          type="password"
          autoComplete="off"
          value={voyageKey}
          onChange={setVoyageKey}
          description={
            needsVoyage
              ? `${nameOf(company)}에는 검색용 모델이 없어 검색은 Voyage가 맡습니다.`
              : "넣으면 찾은 기억의 순위를 한 번 더 매깁니다. 없어도 검색됩니다."
          }
        />
      ) : null}
      {!ai.can_save_keys && (needsKey || needsVoyage) ? (
        <p className="text-sm text-fg-muted">
          서버에 MEMORY_SECRET_KEY가 없어 키를 저장할 수 없습니다. 이 값을 넣거나 키를 환경 변수로 주세요.
        </p>
      ) : null}

      {company?.preset ? <Models ai={ai} company={company} isCurrent={picked === current} /> : null}
      <Failure error={save.error} />
      <div>
        <Button type="submit" disabled={!ready || save.isPending}>
          {save.isPending ? "키와 모델을 확인하는 중입니다" : "확인하고 저장"}
        </Button>
      </div>
    </form>
  );
}

const KEY_NOTE: Partial<Record<ProviderId, string>> = {
  gemini: "무료 등급의 키로 보낸 글은 Google이 제품 개선에 씁니다. 결제를 켠 키를 권합니다.",
  anthropic: "Claude 구독이 아니라 Anthropic API 키입니다. 요금도 따로 냅니다.",
};

/** What will do the work once this is saved. */
function Models({ ai, company, isCurrent }: { ai: Ai; company: AiProvider; isCurrent: boolean }) {
  const preset = company.preset!;
  const llm = isCurrent && ai.llm ? ai.llm : preset;
  const search = ai.switching ?? ai.embed;
  const rows = [
    ["노트 뽑기", llm.extract_model],
    ["페이지 정리", llm.dream_model],
    ["검색", search ? `${search.model} (지금 그대로)` : preset.embed_model],
  ];
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm">
      {rows.map(([work, model]) => (
        <div key={work} className="contents">
          <dt className="text-fg-muted">{work}</dt>
          <dd className="min-w-0 break-words">{model}</dd>
        </div>
      ))}
    </dl>
  );
}
