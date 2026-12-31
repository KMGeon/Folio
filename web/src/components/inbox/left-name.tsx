"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { createAgent, type InboxAgent } from "@/lib/api/inbox";

/**
 * A name that is no agent: only old letters still say it. There is nothing to switch off or edit,
 * so the one thing offered is to make an agent of it again. An old name may have a shape the server
 * no longer takes; its words then say what a name looks like.
 */
export function LeftName({ agent, onChanged }: { agent: InboxAgent; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const make = async () => {
    setBusy(true);
    setError(null);
    try {
      await createAgent(agent.name);
      notify.success(`${agent.name} 에이전트를 만들었습니다`, "프로그램의 설정에 이 이름을 넣으면 연결됩니다");
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col items-start gap-2">
      <span className="text-sm font-medium text-fg">편지에만 남은 이름입니다</span>
      <p className="text-sm text-fg-muted">
        지금은 이 이름을 쓰는 에이전트가 없어 끄거나 고칠 것이 없습니다. 전에 주고받은 편지는 그대로 볼 수 있습니다. 이 이름을 다시 쓰려면
        에이전트를 만드세요.
      </p>
      <Button variant="outline" size="sm" disabled={busy} onClick={() => void make()}>
        <Plus aria-hidden />
        {busy ? "만드는 중입니다" : "이 이름으로 에이전트 만들기"}
      </Button>
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
