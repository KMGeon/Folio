"use client";

import { useState } from "react";

import { FormDialog } from "@/components/app/form-dialog";
import { notify } from "@/components/app/notify";
import { SelectField } from "@/components/app/select-field";
import { errorMessage } from "@/components/app/states";
import { saveEmbed, saveKey, saveLlm, useAiModels, useSaveAi, type AiSettings as Ai, type ProviderId } from "@/lib/api/ai";
import { formatNumber } from "@/lib/format";

import { CompanyPicker, hasKey, inOrder, isKey, KeyField, nameOf } from "./ai-parts";
import { modelOf, WORKS, type PickedWork } from "./ai-rows";

/** The model a company starts with for this work: the one its preset names. */
function recommended(ai: Ai, work: PickedWork, provider: ProviderId): string {
  if (work === "embed") return ai.providers.find((p) => p.preset?.embed_provider === provider)?.preset?.embed_model ?? "";
  const preset = ai.providers.find((p) => p.id === provider)?.preset;
  return (work === "extract" ? preset?.extract_model : preset?.dream_model) ?? "";
}

/** One kind of work, its company and its model. A company without a key asks for it right here. */
export function ModelDialog({ ai, work, onClose }: { ai: Ai; work: PickedWork; onClose: () => void }) {
  const { name, about } = WORKS.find((w) => w.id === work)!;
  // While the index is rebuilt for a new search model, that one is the choice to change.
  const now = (work === "embed" && ai.switching) || modelOf(ai, work);
  const companies = inOrder(ai.providers).filter((p) => (work === "embed" ? p.embed : p.llm));
  const [provider, setProvider] = useState<ProviderId>(now?.provider ?? companies[0].id);
  const [model, setModel] = useState(now?.model ?? recommended(ai, work, provider));
  const [key, setKey] = useState("");
  const company = companies.find((p) => p.id === provider)!;
  const needsKey = !hasKey(ai, provider);
  const models = useAiModels(provider, !needsKey);
  const giveKey = useSaveAi(saveKey);
  const tidy = useSaveAi(saveLlm);
  const search = useSaveAi(saveEmbed);

  const isSame = provider === now?.provider && model === now.model;
  const listed = (work === "embed" ? models.data?.embed : models.data?.llm) ?? [];
  // The model in use stays choosable even when the company no longer lists it.
  const options = model && !listed.includes(model) ? [model, ...listed] : listed;
  const note = work === "extract" ? "자주 부릅니다. 작은 모델을 권합니다." : work === "dream" ? "큰 모델을 권합니다." : "";

  async function submit() {
    // The key first: with it saved, a model the company refuses can be picked again without typing it twice.
    if (needsKey) await giveKey.mutateAsync({ provider, key: key.trim() });
    if (isSame) return void notify.success(`${nameOf(company)} 키를 저장했습니다`);
    if (work === "embed") {
      const after = await search.mutateAsync({ provider, model });
      return void notify.success(after.switching ? "새 모델로 검색 색인을 만들기 시작했습니다" : "검색 모델을 바꿨습니다");
    }
    const llm = ai.llm!;
    await tidy.mutateAsync(
      work === "extract"
        ? { provider, extract_model: model, dream_provider: llm.dream_provider, dream_model: llm.dream_model }
        : { provider: llm.provider, extract_model: llm.extract_model, dream_provider: provider, dream_model: model },
    );
    notify.success(`${name} 모델을 바꿨습니다`);
  }

  return (
    <FormDialog
      title={`${name} 모델 바꾸기`}
      subtitle={`${about}. ${note}`.trim()}
      submitLabel="확인하고 저장"
      ready={model !== "" && (needsKey ? isKey(key) : !isSame)}
      onSubmit={submit}
      onClose={onClose}
    >
      <CompanyPicker
        companies={companies}
        value={provider}
        onChange={(next) => {
          setProvider(next);
          setModel(next === now?.provider ? now.model : recommended(ai, work, next));
          setKey(""); // one company's key never goes to another
        }}
      />
      {needsKey ? <KeyField ai={ai} provider={company} value={key} onChange={setKey} /> : null}
      <div className="flex flex-col gap-1.5">
        <SelectField
          label="모델"
          value={model}
          onChange={setModel}
          disabled={!options.length}
          options={options.map((m) => ({ value: m, label: m }))}
          className="w-full"
        />
        {needsKey ? <p className="text-xs text-fg-muted">키를 저장하면 이 회사의 다른 모델도 고를 수 있습니다.</p> : null}
      </div>
      {models.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(models.error)}
        </p>
      ) : null}
      {work !== "embed" ? (
        <p className="text-sm text-fg-muted">바꿔도 지금까지의 기억은 그대로입니다.</p>
      ) : !isSame && ai.index.chunks > 0 ? (
        <p className="text-sm">
          저장하면 기억 조각 {formatNumber(ai.index.chunks)}개(글자 {formatNumber(ai.index.chars)}자)를 이 회사로 보내 색인을 다시
          만듭니다. 그만큼 비용이 듭니다. 끝날 때까지는 지금 모델로 검색합니다.
        </p>
      ) : null}
    </FormDialog>
  );
}
