"use client";

import { useState, type FormEvent } from "react";

import { Modal } from "@/components/app/modal";
import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { TextField } from "@/components/app/text-field";
import { Button } from "@/components/ui/button";
import { createAgent } from "@/lib/api/inbox";

/** Puts a name in the address book ahead of its first request. What a name may look like is the server's to say. */
export function NewAgentDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleOpenChange = (next: boolean) => {
    if (busy) return;
    if (!next) {
      setName("");
      setError(null);
    }
    onOpenChange(next);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const made = await createAgent(name.trim());
      notify.success(`${made.name} 에이전트를 만들었습니다`, "프로그램의 설정에 이 이름을 넣으면 연결됩니다");
      setName("");
      onOpenChange(false);
      onCreated(made.name);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onOpenChange={handleOpenChange}
      locked={busy}
      title="새 에이전트"
      description="꼭 미리 만들지 않아도 됩니다. 프로그램이 새 이름을 밝히며 접속하면 저절로 올라옵니다. 미리 만들면 접속하기 전에도 편지를 받아 둘 수 있습니다."
      onSubmit={(e) => void submit(e)}
      footer={
        <>
          <Button variant="outline" disabled={busy} onClick={() => handleOpenChange(false)}>
            취소
          </Button>
          <Button type="submit" disabled={!name.trim() || busy}>
            {busy ? "만드는 중입니다" : "만들기"}
          </Button>
        </>
      }
    >
      <TextField
        label="에이전트 이름"
        description="편지 주소가 됩니다. 영어 소문자·숫자·하이픈으로 40자까지. 나중에 바꿀 수 없습니다."
        value={name}
        onChange={setName}
        disabled={busy}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        placeholder="예: research-bot"
      />
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </Modal>
  );
}
