"use client";

import { useState } from "react";

import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { FormDialog } from "@/components/app/form-dialog";
import { notify } from "@/components/app/notify";
import { deleteKey, saveKey, useSaveAi, type AiProvider, type AiSettings as Ai } from "@/lib/api/ai";

import { isKey, KeyField, nameOf } from "./ai-parts";

type Props = { ai: Ai; provider: AiProvider; onClose: () => void };

export function EditKey({ ai, provider, onClose }: Props) {
  const [value, setValue] = useState("");
  const save = useSaveAi(saveKey);
  return (
    <FormDialog
      title={`${nameOf(provider)} 키 ${provider.key ? "바꾸기" : "넣기"}`}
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
      <KeyField ai={ai} provider={provider} value={value} onChange={setValue} />
    </FormDialog>
  );
}

export function RemoveKey({ provider, onClose }: Omit<Props, "ai">) {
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
