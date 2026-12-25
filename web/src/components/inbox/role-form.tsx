"use client";

import { Pencil, Save } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { TextField } from "@/components/app/text-field";
import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { ROLE_MAX, saveAgentRole, type InboxAgent } from "@/lib/api/inbox";

/**
 * The agent's line in the address book (`GET /mcp/inbox/agents`): what to hand it.
 * Other agents read it to pick who to write to, so it is one short line.
 */
export function RoleForm({ agent, onChanged }: { agent: InboxAgent; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [role, setRole] = useState(agent.role);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const tooLong = role.trim().length > ROLE_MAX;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (tooLong) return;
    setBusy(true);
    setError(null);
    try {
      await saveAgentRole(agent.name, role.trim());
      notify.success("하는 일을 저장했습니다");
      setEditing(false);
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (!editing) {
    return (
      <div className="flex flex-wrap items-start gap-2 text-sm">
        <p className={agent.role ? "min-w-0 flex-1 text-fg" : "min-w-0 flex-1 text-fg-faint"}>
          {agent.role || "아직 적지 않았습니다. 다른 에이전트가 맡길 일을 고를 때 이 한 줄을 봅니다."}
        </p>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setRole(agent.role);
            setEditing(true);
          }}
        >
          <Pencil aria-hidden />
          하는 일 고치기
        </Button>
      </div>
    );
  }

  return (
    <form className="flex flex-col gap-2" onSubmit={(e) => void save(e)}>
      <TextField
        label="하는 일"
        description={`다른 에이전트가 주소록에서 보는 한 줄입니다. ${ROLE_MAX}자까지.`}
        value={role}
        placeholder="예: 맥미니 상주. 브라우저와 데스크톱 조작, 오래 걸리는 일"
        autoComplete="off"
        disabled={busy}
        onChange={setRole}
        error={tooLong ? `${ROLE_MAX}자까지 적을 수 있습니다` : undefined}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" type="submit" disabled={busy || tooLong}>
          <Save aria-hidden />
          {busy ? "저장하는 중입니다" : "저장"}
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={busy}
          onClick={() => setEditing(false)}
        >
          취소
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </form>
  );
}
