"use client";

import { useState } from "react";

import { FormDialog } from "@/components/app/form-dialog";
import { notify } from "@/components/app/notify";
import { saveSetup, useSaveAi, type AiProvider, type AiSettings as Ai, type ProviderId } from "@/lib/api/ai";

import { CompanyPicker, hasKey, inOrder, isKey, KeyField, nameOf } from "./ai-parts";

/**
 * Pick a company, give its key, and tidying and search both work. A company without a search model
 * (Claude) asks for a second key. A search model already in use is never changed from here: that
 * would send every memory out again.
 */
export function SetupDialog({ ai, onClose }: { ai: Ai; onClose: () => void }) {
  const companies = inOrder(ai.providers.filter((p) => p.preset));
  const current = ai.llm && ai.llm.provider === ai.llm.dream_provider ? ai.llm.provider : "";
  const [picked, setPicked] = useState<ProviderId | "">(ai.llm ? current : companies[0].id);
  const [key, setKey] = useState("");
  const [searchKey, setSearchKey] = useState("");
  const save = useSaveAi(saveSetup);

  const company = companies.find((p) => p.id === picked);
  const needsKey = company !== undefined && !hasKey(ai, company.id);
  const searches = ai.switching ?? ai.embed;
  const isRunning = ai.llm !== null && searches !== null;
  const searcher = ai.providers.find((p) => p.id === company?.preset?.embed_provider);
  const needsSearchKey = !searches && searcher !== undefined && searcher !== company && !hasKey(ai, searcher.id);
  const ready =
    company !== undefined &&
    (picked !== current || !searches || needsKey) &&
    (!needsKey || isKey(key)) &&
    (!needsSearchKey || isKey(searchKey));

  return (
    <FormDialog
      title={isRunning ? "회사 한 번에 바꾸기" : "AI 회사 고르기"}
      subtitle={isRunning ? "노트 뽑기와 페이지 정리를 한 회사에 맡깁니다." : "회사를 고르면 모델은 알아서 정해집니다."}
      submitLabel="확인하고 저장"
      ready={ready}
      onSubmit={async () => {
        if (!company) return;
        await save.mutateAsync({
          provider: company.id,
          key: needsKey ? key.trim() : null,
          voyage_key: needsSearchKey ? searchKey.trim() : null,
        });
        notify.success("AI 설정을 저장했습니다");
      }}
      onClose={onClose}
    >
      <CompanyPicker
        companies={companies}
        value={picked}
        onChange={(next) => {
          setPicked(next);
          setKey(""); // one company's key never goes to another
        }}
      />
      {company ? null : <p className="text-sm text-fg-muted">지금은 두 회사에 나눠 맡기고 있습니다. 하나로 바꾸려면 고르세요.</p>}
      {company && needsKey ? <KeyField ai={ai} provider={company} value={key} onChange={setKey} /> : null}
      {company && needsSearchKey ? (
        <KeyField
          ai={ai}
          provider={searcher}
          value={searchKey}
          onChange={setSearchKey}
          description={`${nameOf(company)}에는 검색용 모델이 없어 검색은 ${nameOf(searcher)}가 맡습니다.`}
        />
      ) : null}
      {company?.preset ? <Models ai={ai} preset={company.preset} isCurrent={picked === current} /> : null}
    </FormDialog>
  );
}

/** What will do the work once this is saved. */
function Models({ ai, preset, isCurrent }: { ai: Ai; preset: NonNullable<AiProvider["preset"]>; isCurrent: boolean }) {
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
