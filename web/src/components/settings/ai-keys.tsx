"use client";

import { KeyRound } from "lucide-react";
import { useState } from "react";

import { CodeBlock } from "@/components/app/code-block";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { FormDialog } from "@/components/app/form-dialog";
import { notify } from "@/components/app/notify";
import { Section } from "@/components/app/section";
import { TextField } from "@/components/app/text-field";
import { Button } from "@/components/ui/button";
import { deleteKey, saveKey, useAiSettings, useSaveAi, type AiProvider, type AiSettings as Ai } from "@/lib/api/ai";

import { hasKey, iconOf, inOrder, isKey, KEY_NOTE, nameOf } from "./ai-parts";

/** Every company's key: what it is used for, and the buttons to give, change and remove it. */
export function AiKeys() {
  // The card next to this one waits for the same answer and shows when it fails.
  const ai = useAiSettings().data;
  if (!ai || ai.fake) return null;
  return (
    <Section title="API 키">
      {ai.can_save_keys ? (
        <p className="text-sm text-fg-muted">키는 암호화해 저장하고, 끝 네 글자만 보입니다.</p>
      ) : (
        <NoSecret />
      )}
      <ul className="mt-1 divide-y divide-line">
        {inOrder(ai.providers).map((p) => (
          <KeyRow key={p.id} ai={ai} provider={p} />
        ))}
      </ul>
    </Section>
  );
}

function KeyRow({ ai, provider }: { ai: Ai; provider: AiProvider }) {
  const [open, setOpen] = useState<"edit" | "remove" | null>(null);
  const name = nameOf(provider);
  const action = provider.key ? "키 바꾸기" : "키 넣기";
  const close = () => setOpen(null);
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-raised">
        {iconOf(provider) ?? <KeyRound aria-hidden className="size-4 text-fg-muted" />}
      </span>
      <div className="min-w-0 flex-1 basis-40">
        <p className="font-semibold">{name}</p>
        {provider.key?.broken ? (
          <p className="text-sm text-danger">저장한 키를 열 수 없습니다. 다시 넣어 주세요</p>
        ) : (
          <p className="text-sm text-fg-muted">{workOf(ai, provider)}</p>
        )}
      </div>
      <div className="ml-auto flex items-center gap-2">
        <KeyState provider={provider} />
        {ai.can_save_keys ? (
          <Button variant="outline" size="sm" className="ml-1" aria-label={`${name} ${action}`} onClick={() => setOpen("edit")}>
            {action}
          </Button>
        ) : null}
        {ai.can_save_keys && provider.key?.source === "saved" ? (
          <Button variant="outline" size="sm" aria-label={`${name} 키 지우기`} onClick={() => setOpen("remove")}>
            지우기
          </Button>
        ) : null}
      </div>
      {open === "edit" ? <EditKey provider={provider} title={`${name} ${action}`} onClose={close} /> : null}
      {open === "remove" ? <RemoveKey provider={provider} onClose={close} /> : null}
    </li>
  );
}

/** The work a company does now or, when it does none, the work it could do. */
function workOf(ai: Ai, p: AiProvider) {
  const now = [
    ai.llm?.provider === p.id ? "노트 뽑기" : null,
    ai.llm?.dream_provider === p.id ? "페이지 정리" : null,
    ai.embed?.provider === p.id || ai.switching?.provider === p.id ? "검색" : null,
    p.id === "voyage" && hasKey(ai, p.id) ? "검색 순위" : null,
  ].filter(Boolean);
  if (now.length) return `${now.join(" · ")}에 쓰는 중`;
  return `${[p.llm ? "정리용" : null, p.embed ? "검색용" : null].filter(Boolean).join(" · ")}으로 쓸 수 있음`;
}

function KeyState({ provider: { key } }: { provider: AiProvider }) {
  if (!key) return <span className="text-sm text-fg-faint">키 없음</span>;
  return <span className="text-sm">{key.source === "env" ? "환경 변수 키" : `····${key.hint}`}</span>;
}

function EditKey({ provider, title, onClose }: { provider: AiProvider; title: string; onClose: () => void }) {
  const [value, setValue] = useState("");
  const save = useSaveAi(saveKey);
  return (
    <FormDialog
      title={title}
      subtitle={
        provider.key?.source === "env"
          ? "맞는 키인지 회사에 물어본 뒤 저장합니다. 저장하면 환경 변수 키 대신 이 키를 씁니다."
          : "맞는 키인지 회사에 물어본 뒤 저장합니다."
      }
      submitLabel="확인하고 저장"
      ready={isKey(value)}
      onSubmit={async () => {
        await save.mutateAsync({ provider: provider.id, key: value.trim() });
        notify.success(`${nameOf(provider)} 키를 저장했습니다`);
      }}
      onClose={onClose}
    >
      <TextField
        label="새 API 키"
        type="password"
        autoComplete="off"
        value={value}
        onChange={setValue}
        description={KEY_NOTE[provider.id]}
      />
    </FormDialog>
  );
}

function RemoveKey({ provider, onClose }: { provider: AiProvider; onClose: () => void }) {
  const remove = useSaveAi(deleteKey);
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`${nameOf(provider)} 키를 지울까요?`}
      description="지운 키는 되살릴 수 없습니다. 다시 쓰려면 새로 넣어야 합니다."
      confirmLabel="지우기"
      onConfirm={async () => {
        await remove.mutateAsync(provider.id);
        notify.success(`${nameOf(provider)} 키를 지웠습니다`);
      }}
    />
  );
}

/** Keys are locked with a secret only the server knows. Without it nothing can be saved here. */
function NoSecret() {
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p>
        서버에 키를 잠글 열쇠(MEMORY_SECRET_KEY)가 없어 여기서는 키를 넣거나 바꿀 수 없습니다. 서버의 환경 변수 파일에 아래처럼 한
        번 넣고 다시 시작하면 단추가 나옵니다. 환경 변수로 준 키는 지금도 그대로 쓰입니다.
      </p>
      <CodeBlock title="터미널" code={'echo "MEMORY_SECRET_KEY=$(openssl rand -hex 32)" >> .env'} />
    </div>
  );
}
