"use client";

import { useState } from "react";

import { CodeBlock } from "@/components/app/code-block";
import { notify } from "@/components/app/notify";
import { Section } from "@/components/app/section";
import { ErrorState, errorMessage, LoadingState } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { checkKeys, useAiSettings, useSaveAi, type AiSettings as Ai, type ProviderId } from "@/lib/api/ai";
import { useUsage } from "@/lib/api/memory";

import { EditKey, RemoveKey } from "./ai-key-dialogs";
import { ModelDialog } from "./ai-model-dialog";
import { AiNotices } from "./ai-notices";
import { hasKey, nameOf } from "./ai-parts";
import { keyRows, type PickedWork } from "./ai-rows";
import { SetupDialog } from "./ai-setup-dialog";
import { CALL_DAYS, KEY_STATE, KeyTable, WorkTable } from "./ai-tables";

/** The AI behind the memory: which model does which work, and every company's key. */
export function AiSettings() {
  const settings = useAiSettings();
  if (settings.data && !settings.data.fake) return <Loaded ai={settings.data} />;
  return (
    <Section title="AI 모델">
      {settings.isPending ? (
        <LoadingState />
      ) : settings.isError ? (
        <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />
      ) : (
        <p className="text-sm text-fg-muted">시험용 가짜 모델로 도는 서버입니다 (MEMORY_FAKE_MODELS).</p>
      )}
    </Section>
  );
}

/** The one window that is open over the tables. */
type Open = { kind: "setup" } | { kind: "model"; work: PickedWork } | { kind: "edit" | "remove"; id: ProviderId };

function Loaded({ ai }: { ai: Ai }) {
  const [open, setOpen] = useState<Open | null>(null);
  // The numbers are only an extra: while they load or when they fail, the tables show "-".
  const usage = useUsage(CALL_DAYS).data?.usage;
  const close = () => setOpen(null);
  const setup = () => setOpen({ kind: "setup" });
  const editKey = (id: ProviderId) => setOpen({ kind: "edit", id });
  const checking = useSaveAi<void>(checkKeys);
  const check = (
    <Button
      variant="outline"
      size="sm"
      disabled={checking.isPending}
      onClick={() =>
        checking.mutate(undefined, {
          onSuccess: (now) => notify.success("회사마다 짧은 요청을 보내 확인했습니다", said(now)),
          onError: (error) => notify.error("확인하지 못했습니다", errorMessage(error)),
        })
      }
    >
      {checking.isPending ? "확인하는 중" : "지금 확인"}
    </Button>
  );
  const provider = open && "id" in open ? ai.providers.find((p) => p.id === open.id) : undefined;
  return (
    <>
      <AiNotices ai={ai} onSetup={setup} onEditKey={editKey} check={check} />
      <Section
        title="AI 모델"
        note="대화와 기억의 글이 고른 회사로 전송됩니다"
        action={
          ai.llm && ai.embed ? (
            <Button variant="outline" size="sm" onClick={setup}>
              회사 한 번에 바꾸기
            </Button>
          ) : null
        }
      >
        <WorkTable ai={ai} usage={usage} onPick={(work) => setOpen({ kind: "model", work })} onSetup={setup} />
      </Section>
      <Section
        title="API 키"
        note={ai.can_save_keys ? "암호화해 저장하고 끝 네 글자만 보입니다" : undefined}
        action={ai.providers.some((p) => hasKey(ai, p.id)) ? check : null}
      >
        {ai.can_save_keys ? null : <NoSecret />}
        <KeyTable ai={ai} usage={usage} onEdit={editKey} onRemove={(id) => setOpen({ kind: "remove", id })} />
      </Section>
      {open?.kind === "setup" ? <SetupDialog ai={ai} onClose={close} /> : null}
      {open?.kind === "model" ? <ModelDialog ai={ai} work={open.work} onClose={close} /> : null}
      {open?.kind === "edit" && provider ? <EditKey ai={ai} provider={provider} onClose={close} /> : null}
      {open?.kind === "remove" && provider ? <RemoveKey provider={provider} onClose={close} /> : null}
    </>
  );
}

/** "Claude 정상, Voyage AI 잔액 없음" */
const said = (ai: Ai) =>
  keyRows(ai)
    .filter((row) => hasKey(ai, row.provider.id))
    .map((row) => `${nameOf(row.provider)} ${KEY_STATE[row.state].label}`)
    .join(", ");

/** Keys are locked with a secret only the server knows. Without it nothing can be saved here. */
function NoSecret() {
  return (
    <div className="mb-2 flex max-w-3xl flex-col gap-2 text-sm">
      <p>
        서버에 키를 잠글 열쇠(MEMORY_SECRET_KEY)가 없어 여기서는 키를 넣거나 바꿀 수 없습니다. 서버의 환경 변수 파일에 아래처럼 한
        번 넣고 다시 시작하면 단추가 나옵니다. 환경 변수로 준 키는 지금도 그대로 쓰입니다.
      </p>
      <CodeBlock title="터미널" code={'echo "MEMORY_SECRET_KEY=$(openssl rand -hex 32)" >> .env'} />
    </div>
  );
}
