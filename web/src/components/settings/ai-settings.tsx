"use client";

import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useId, useState, type ReactNode } from "react";

import { FormDialog } from "@/components/app/form-dialog";
import { ErrorState, errorMessage, LoadingState } from "@/components/app/states";
import {
  deleteKey,
  saveEmbed,
  saveKey,
  saveLlm,
  useAiModels,
  useAiSettings,
  useSaveAi,
  type AiProvider,
  type AiSettings as Ai,
  type ProviderId,
} from "@/lib/api/ai";
import { formatNumber } from "@/lib/format";

/**
 * The AI companies behind the memory: their keys, the models that tidy notes into pages,
 * and the model that search runs on. Two choices, because Anthropic has no search model.
 */
export function AiSettings() {
  const settings = useAiSettings();
  return (
    <section className="min-w-0 rounded-lg border border-line bg-surface p-4" aria-labelledby="ai-title">
      <h2 id="ai-title" className="text-lg font-semibold">
        AI 모델
      </h2>
      <p className="mt-1 text-sm text-fg-muted">
        정리용은 대화를 읽고 기억 페이지를 쓰고, 검색용은 비슷한 기억을 찾습니다. 대화와 기억의 글이 고른 회사로 전송됩니다.
      </p>
      {settings.isPending ? (
        <LoadingState />
      ) : settings.isError ? (
        <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />
      ) : settings.data.fake ? (
        <p className="mt-4 text-sm text-fg-muted">시험용 가짜 모델로 도는 서버입니다 (MEMORY_FAKE_MODELS).</p>
      ) : (
        <Editor ai={settings.data} />
      )}
    </section>
  );
}

function Editor({ ai }: { ai: Ai }) {
  return (
    <>
      <Missing ai={ai} />
      <Keys ai={ai} />
      {/* A saved change arrives as new props; the key starts the form over from what is saved. */}
      <LlmForm key={JSON.stringify(ai.llm)} ai={ai} />
      <EmbedForm key={JSON.stringify([ai.embed, ai.switching?.provider, ai.switching?.model])} ai={ai} />
    </>
  );
}

function Missing({ ai }: { ai: Ai }) {
  const off = [
    ai.llm ? null : "정리용 모델이 없어 새 대화가 기억으로 정리되지 않고 기다립니다.",
    ai.embed ? null : "검색용 모델이 없어 새 기억을 저장할 수 없고, 검색은 같은 낱말만 찾습니다.",
  ].filter((line) => line !== null);
  if (!off.length) return null;
  return (
    <div role="status" className="mt-4 rounded-md border border-line bg-raised p-4 text-sm">
      <p className="font-semibold">아직 설정이 끝나지 않았습니다</p>
      {off.map((line) => (
        <p key={line} className="mt-1 text-fg-muted">
          {line}
        </p>
      ))}
    </div>
  );
}

function Keys({ ai }: { ai: Ai }) {
  const [editing, setEditing] = useState<AiProvider | null>(null);
  const save = useSaveAi(saveKey);
  const remove = useSaveAi(deleteKey);
  return (
    <div className="mt-6">
      <h3 className="font-semibold">API 키</h3>
      {ai.can_save_keys ? null : (
        <p className="mt-1 text-sm text-fg-muted">
          서버에 MEMORY_SECRET_KEY가 없어 여기서는 키를 저장할 수 없습니다. 환경 변수로 준 키는 그대로 쓸 수 있습니다.
        </p>
      )}
      <ul className="mt-2 divide-y divide-line">
        {ai.providers.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
            <div>
              <p>{p.label}</p>
              <p className="text-sm text-fg-muted">
                {[p.llm ? "정리용" : null, p.embed ? "검색용" : null].filter(Boolean).join(" · ")} · <KeyState provider={p} />
              </p>
            </div>
            {ai.can_save_keys ? (
              <div className="flex gap-2">
                <Button
                  label={p.key ? "키 바꾸기" : "키 넣기"}
                  aria-label={`${p.label} ${p.key ? "키 바꾸기" : "키 넣기"}`}
                  size="sm"
                  isDisabled={remove.isPending}
                  onClick={() => setEditing(p)}
                />
                {p.key?.source === "saved" ? (
                  <Button
                    label="지우기"
                    aria-label={`${p.label} 키 지우기`}
                    size="sm"
                    isDisabled={remove.isPending}
                    onClick={() => remove.mutate(p.id)}
                  />
                ) : null}
              </div>
            ) : null}
          </li>
        ))}
      </ul>
      <Failure error={remove.error} />
      {editing ? (
        <KeyDialog
          provider={editing}
          onSave={(value) => save.mutateAsync({ provider: editing.id, key: value })}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </div>
  );
}

function KeyState({ provider: { key } }: { provider: AiProvider }) {
  if (!key) return "키 없음";
  if (key.broken) return <span className="text-danger">저장한 키를 열 수 없습니다. 다시 넣어 주세요</span>;
  return key.source === "env" ? "환경 변수 키 사용" : `저장된 키 ····${key.hint}`;
}

function KeyDialog({
  provider,
  onSave,
  onClose,
}: {
  provider: AiProvider;
  onSave: (key: string) => Promise<unknown>;
  onClose: () => void;
}) {
  const [value, setValue] = useState("");
  return (
    <FormDialog
      title={`${provider.label} API 키`}
      subtitle="회사에 물어 맞는 키인지 확인한 뒤 암호화해 저장합니다. 저장한 키는 다시 볼 수 없습니다."
      submitLabel="확인하고 저장"
      ready={value.trim().length >= 8}
      onSubmit={() => onSave(value.trim())}
      onClose={onClose}
    >
      <TextInput label="API 키" type="password" value={value} onChange={(v) => setValue(v)} autoComplete="off" />
    </FormDialog>
  );
}

function LlmForm({ ai }: { ai: Ai }) {
  const [provider, setProvider] = useState<ProviderId | "">(ai.llm?.provider ?? "");
  const [extract, setExtract] = useState(ai.llm?.extract_model ?? "");
  const [dream, setDream] = useState(ai.llm?.dream_model ?? "");
  const models = useAiModels(provider, hasKey(ai, provider));
  const save = useSaveAi(saveLlm);
  const same = provider === ai.llm?.provider && extract === ai.llm?.extract_model && dream === ai.llm?.dream_model;
  return (
    <Choice
      title="정리용"
      note="바꿔도 지금까지의 기억은 그대로입니다."
      busy={save.isPending}
      busyLabel="모델을 불러 확인하는 중입니다"
      ready={provider !== "" && extract !== "" && dream !== "" && !same}
      error={save.error ?? models.error}
      onSave={() => provider && save.mutate({ provider, extract_model: extract, dream_model: dream })}
    >
      <ProviderSelect
        ai={ai}
        use="llm"
        value={provider}
        onChange={(next) => {
          setProvider(next);
          setExtract("");
          setDream("");
        }}
      />
      <ModelSelect label="노트 뽑기 모델 (자주 부름, 작은 모델 추천)" value={extract} options={models.data?.llm} onChange={setExtract} />
      <ModelSelect label="페이지 정리 모델 (큰 모델 추천)" value={dream} options={models.data?.llm} onChange={setDream} />
    </Choice>
  );
}

function EmbedForm({ ai }: { ai: Ai }) {
  const chosen = ai.switching ?? ai.embed;
  const [provider, setProvider] = useState<ProviderId | "">(chosen?.provider ?? "");
  const [model, setModel] = useState(chosen?.model ?? "");
  const models = useAiModels(provider, hasKey(ai, provider));
  const save = useSaveAi(saveEmbed);
  const same = provider === chosen?.provider && model === chosen?.model;
  const ready = provider !== "" && model !== "" && !same;
  return (
    <Choice
      title="검색용"
      note={ai.providers.some((p) => p.id === "voyage" && p.key) ? undefined : "Voyage 키가 있으면 찾은 기억의 순위를 한 번 더 매깁니다."}
      busy={save.isPending}
      busyLabel="모델을 불러 확인하는 중입니다"
      ready={ready}
      error={save.error ?? models.error}
      onSave={() => provider && save.mutate({ provider, model })}
    >
      <ProviderSelect
        ai={ai}
        use="embed"
        value={provider}
        onChange={(next) => {
          setProvider(next);
          setModel("");
        }}
      />
      <ModelSelect label="검색 모델" value={model} options={models.data?.embed} onChange={setModel} />
      {ready && ai.index.chunks > 0 ? (
        <p className="text-sm">
          저장하면 기억 조각 {formatNumber(ai.index.chunks)}개(글자 {formatNumber(ai.index.chars)}자)를 이 회사로 보내 색인을 다시
          만듭니다. 그만큼 비용이 듭니다. 끝날 때까지는 지금 모델로 검색합니다.
        </p>
      ) : null}
      {ai.switching ? <Switching switching={ai.switching} /> : null}
    </Choice>
  );
}

function Switching({ switching: s }: { switching: NonNullable<Ai["switching"]> }) {
  return (
    <div role="status" className="text-sm">
      <p>
        {s.model}(으)로 색인을 다시 만드는 중입니다: {formatNumber(s.done)} / {formatNumber(s.total)}
      </p>
      <progress aria-label="색인 다시 만들기" className="mt-1 h-2 w-full accent-current" value={s.done} max={Math.max(s.total, 1)} />
      {s.error ? <p className="mt-1 text-danger">잠시 멈췄습니다. 자동으로 다시 시도합니다: {s.error}</p> : null}
    </div>
  );
}

function Choice({
  title,
  note,
  busy,
  busyLabel,
  ready,
  error,
  onSave,
  children,
}: {
  title: string;
  note?: string;
  busy: boolean;
  busyLabel: string;
  ready: boolean;
  error: unknown;
  onSave: () => void;
  children: ReactNode;
}) {
  return (
    <form
      aria-label={title}
      className="mt-6 flex flex-col gap-3 border-t border-line pt-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !busy) onSave();
      }}
    >
      <h3 className="font-semibold">{title}</h3>
      {note ? <p className="text-sm text-fg-muted">{note}</p> : null}
      {children}
      <Failure error={error} />
      <div>
        <Button type="submit" variant="primary" label={busy ? busyLabel : "저장"} isDisabled={!ready || busy} />
      </div>
    </form>
  );
}

const hasKey = (ai: Ai, id: string) => ai.providers.some((p) => p.id === id && p.key && !p.key.broken);

function ProviderSelect({
  ai,
  use,
  value,
  onChange,
}: {
  ai: Ai;
  use: "llm" | "embed";
  value: ProviderId | "";
  onChange: (value: ProviderId | "") => void;
}) {
  return (
    <Select label="회사" value={value} onChange={(v) => onChange(v as ProviderId | "")}>
      <option value="">고르세요</option>
      {ai.providers
        .filter((p) => p[use])
        .map((p) => (
          <option key={p.id} value={p.id} disabled={!hasKey(ai, p.id)}>
            {hasKey(ai, p.id) ? p.label : `${p.label} (키를 먼저 넣으세요)`}
          </option>
        ))}
    </Select>
  );
}

function ModelSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[] | undefined;
  onChange: (value: string) => void;
}) {
  // The model in use stays choosable even when the company no longer lists it.
  const all = value && !options?.includes(value) ? [value, ...(options ?? [])] : (options ?? []);
  return (
    <Select label={label} value={value} onChange={onChange} disabled={!all.length}>
      <option value="">고르세요</option>
      {all.map((m) => (
        <option key={m} value={m}>
          {m}
        </option>
      ))}
    </Select>
  );
}

function Select({
  label,
  value,
  disabled,
  onChange,
  children,
}: {
  label: string;
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm text-fg-muted">
        {label}
      </label>
      <select
        id={id}
        className="w-full max-w-md rounded border border-line bg-surface px-3 py-2 text-fg disabled:text-fg-faint"
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      >
        {children}
      </select>
    </div>
  );
}

function Failure({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-danger">
      {errorMessage(error)}
    </p>
  );
}
