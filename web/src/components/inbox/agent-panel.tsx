"use client";

import { FileText, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isRegistered, type InboxAgent, type InboxMessage } from "@/lib/api/inbox";
import { READ_VIA_LABELS, RECEIVE_HINTS, RECEIVE_LABELS, displayName, lastReadVia, lastSeen, suggestStyle } from "@/lib/inbox/letters";
import { formatDateTime, formatNumber, formatRelative } from "@/lib/format";

import { AgentMark } from "./agent-avatar";
import { AgentSwitch } from "./agent-switch";
import { LeftName } from "./left-name";
import { RoleForm } from "./role-form";
import { WebhookForm } from "./webhook-form";

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-md bg-raised px-3 py-2">
      <span className="text-xs text-fg-muted">{label}</span>
      <span className="text-base font-semibold text-fg tabular-nums">{value}</span>
      {sub ? <span className="text-xs text-fg-faint">{sub}</span> : null}
    </div>
  );
}

/** Where the agent connects from: when, in which program, with which token. */
function Connection({ agent }: { agent: InboxAgent }) {
  const seen = lastSeen(agent);
  return (
    <dl aria-label="접속" className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
      <dt className="text-fg-muted">마지막 접속</dt>
      <dd className="text-fg tabular-nums">{seen ? <time dateTime={seen} title={formatDateTime(seen)}>{formatRelative(seen)}</time> : "기록 없음"}</dd>
      <dt className="text-fg-muted">도구</dt>
      <dd className="break-words text-fg">{agent.tool ?? "모름"}</dd>
      <dt className="text-fg-muted">마지막으로 쓴 토큰</dt>
      <dd className="break-words text-fg">{agent.last_token ?? "기록 없음"}</dd>
      {agent.token_count > 0 ? (
        <>
          <dt className="text-fg-muted">이 이름에 고정한 토큰</dt>
          <dd className="text-fg tabular-nums">{formatNumber(agent.token_count)}개</dd>
        </>
      ) : null}
    </dl>
  );
}

/**
 * The picked agent: when and from where it connects, its numbers, how letters reach it, its webhook, and a way to
 * the instructions to paste into it. For the user ("나") only the numbers. An agent
 * switched off and a name left only in letters keep what is known of them; what the server would
 * refuse for them is not offered.
 */
export function AgentPanel({
  agent,
  tone,
  messages,
  onClose,
  onHandoff,
  onChanged,
}: {
  agent: InboxAgent;
  tone: number | undefined;
  /** Letters already loaded, to tell how the agent last read one. */
  messages: InboxMessage[];
  onClose: () => void;
  onHandoff: () => void;
  onChanged: () => void;
}) {
  const via = lastReadVia(agent.name, messages);
  const style = suggestStyle(agent);
  const name = displayName(agent.name);
  const registered = isRegistered(agent);
  const isOn = registered && !agent.retired;

  return (
    <section aria-label={`${name} 자세히`} className="rounded-lg border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
        <AgentMark name={agent.name} tone={tone} className="size-3" />
        <span className="min-w-0 text-base font-semibold wrap-anywhere text-fg">{name}</span>
        {isOn ? null : <Badge>{registered ? "꺼짐" : "이름만"}</Badge>}
        <span className="ml-auto flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label="자세히 닫기"
          >
            <X aria-hidden />
          </Button>
        </span>
      </div>

      <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-fg">하는 일</span>
            {isOn ? (
              <RoleForm key={agent.name} agent={agent} onChanged={onChanged} />
            ) : (
              <p className="text-sm text-fg-faint">{agent.role || "적어 둔 것이 없습니다"}</p>
            )}
          </div>
          {agent.is_me || !registered ? null : <Connection agent={agent} />}
          <div className="grid grid-cols-3 gap-2">
            <Stat label="안 읽은 편지" value={formatNumber(agent.unread)} />
            <Stat label="보낸 편지" value={formatNumber(agent.sent)} />
            <Stat label="받은 편지" value={formatNumber(agent.received)} />
          </div>
          {agent.is_me ? (
            <p className="text-sm text-fg-muted">나에게 온 편지는 아래 대화에서 읽고, &lsquo;읽음으로 표시&rsquo;로 정리합니다.</p>
          ) : !isOn ? null : (
            <div className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-fg">편지를 받는 방식</span>
              <ul className="flex flex-col gap-1 text-fg-muted">
                <li>
                  <span className="text-fg">{agent.webhook ? "웹훅 켜짐" : "웹훅 꺼짐"}</span>
                  {" · "}
                  {agent.webhook ? RECEIVE_HINTS.webhook : "에이전트가 가져가야 받습니다"}
                </li>
                <li>
                  최근 읽은 방식: <span className="text-fg">{via ? READ_VIA_LABELS[via] : "아직 없음"}</span>
                </li>
                <li>
                  주소록에 보이는 속도: <span className="text-fg">{agent.reply_speed}</span>
                </li>
                {style ? (
                  <li>
                    어울리는 안내문: <span className="text-fg">{RECEIVE_LABELS[style]}</span> — {RECEIVE_HINTS[style]}
                  </li>
                ) : null}
              </ul>
              <span>
                <Button variant="outline" size="sm" onClick={onHandoff}>
                  <FileText aria-hidden />
                  에이전트에 붙일 안내문
                </Button>
              </span>
            </div>
          )}
        </div>
        {agent.is_me ? null : (
          <div className="flex flex-col gap-4">
            {!isOn ? null : (
              <div className="flex flex-col gap-2">
                <span className="text-sm font-medium text-fg">웹훅</span>
                <WebhookForm key={agent.name} agent={agent} onChanged={onChanged} />
              </div>
            )}
            {registered ? (
              <AgentSwitch key={agent.name} agent={agent} onChanged={onChanged} />
            ) : (
              <LeftName key={agent.name} agent={agent} onChanged={onChanged} />
            )}
          </div>
        )}
      </div>
    </section>
  );
}
