"use client";

import { Power } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { restoreAgent, retireAgent, type InboxAgent } from "@/lib/api/inbox";

/** Switches an agent off, after asking once more, or on again. Nothing it wrote is lost either way. */
export function AgentSwitch({ agent, onChanged }: { agent: InboxAgent; onChanged: () => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  const retire = async () => {
    await retireAgent(agent.name);
    notify.success(`${agent.name} 에이전트를 껐습니다`, "전에 주고받은 편지와 기억은 그대로 남습니다");
    onChanged();
  };

  const restore = async () => {
    setBusy(true);
    try {
      await restoreAgent(agent.name);
      notify.success(`${agent.name} 에이전트를 다시 켰습니다`);
      onChanged();
    } catch (e) {
      notify.error("다시 켜지 못했습니다", errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col items-start gap-2">
      <span className="text-sm font-medium text-fg">{agent.retired ? "꺼 둔 에이전트" : "그만 쓰기"}</span>
      <p className="text-sm text-fg-muted">
        {agent.retired
          ? "이 이름으로는 기억과 우편함을 쓸 수 없고, 다른 에이전트의 주소록에도 나오지 않습니다."
          : "이 봇을 더 쓰지 않으면 끄세요. 토큰을 폐기하지 않아도 이 이름만 막힙니다."}
      </p>
      {agent.retired ? (
        <Button variant="outline" size="sm" disabled={busy} onClick={() => void restore()}>
          <Power aria-hidden />
          {busy ? "켜는 중입니다" : "다시 켜기"}
        </Button>
      ) : (
        <Button variant="outline" size="sm" onClick={() => setAsking(true)}>
          <Power aria-hidden />
          에이전트 끄기
        </Button>
      )}
      <ConfirmDialog
        open={asking}
        onOpenChange={setAsking}
        title={`${agent.name} 에이전트를 끌까요?`}
        description="끄면 이 이름으로는 기억과 우편함을 쓸 수 없고, 다른 에이전트가 편지를 보낼 수도 없습니다. 전에 주고받은 편지와 기억은 남고, 언제든 다시 켤 수 있습니다."
        confirmLabel="끄기"
        onConfirm={retire}
      />
    </div>
  );
}
