"use client";

import { Button } from "@astryxdesign/core/Button";
import { FileText, Inbox, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import type { InboxAgent } from "@/lib/api/inbox";
import { displayName, type InboxSummary } from "@/lib/inbox/letters";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AgentAvatar } from "./agent-avatar";

function UnreadCount({ count }: { count: number }) {
  if (!count) return null;
  return (
    <span
      aria-hidden
      className="ml-auto shrink-0 rounded-full bg-danger-muted px-1.5 text-[11px] leading-[18px] font-semibold text-danger tabular-nums"
    >
      {formatNumber(count)}
    </span>
  );
}

function Row({
  label,
  sub,
  face,
  unread,
  active,
  onClick,
}: {
  label: string;
  sub: string;
  face: ReactNode;
  unread: number;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <li className="shrink-0 md:shrink">
      <button
        type="button"
        aria-pressed={active}
        aria-label={unread ? `${label}, 안 읽은 편지 ${formatNumber(unread)}통` : label}
        onClick={onClick}
        className={cn(
          "flex w-full cursor-pointer items-center gap-2.5 rounded-full border px-3 py-1.5 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand md:rounded-md md:border-transparent md:px-2.5 md:py-2",
          active
            ? "border-line-strong bg-raised text-fg md:border-transparent"
            : "border-line text-fg-muted hover:bg-raised/60 hover:text-fg",
        )}
      >
        {face}
        <span className="flex min-w-0 flex-col">
          <span className={cn("truncate text-sm whitespace-nowrap", active ? "font-semibold text-fg" : "text-fg")}>{label}</span>
          <span className="hidden truncate text-xs text-fg-faint md:block">{sub}</span>
        </span>
        <UnreadCount count={unread} />
      </button>
    </li>
  );
}

/** What an agent does, or why it cannot read letters yet. */
function agentLine(a: InboxAgent): string {
  if (a.is_me) return a.role || "folio를 쓰는 사람";
  if (a.token_count === 0) return "연결 안 됨 · 토큰 없음";
  return a.role || "하는 일을 아직 적지 않았습니다";
}

/**
 * The left column: every letter, then the user and each agent. Picking one opens the
 * conversation with it on the right. On a phone the list becomes a row that scrolls sideways.
 */
export function AddressBook({
  agents,
  tones,
  summary,
  selected,
  onSelect,
  onHandoff,
  onRelease,
}: {
  agents: InboxAgent[];
  tones: Map<string, number>;
  summary: InboxSummary | null;
  selected: string | null;
  onSelect: (name: string | null) => void;
  onHandoff: () => void;
  /** Opens the version status window; left out, the button is not shown. */
  onRelease?: () => void;
}) {
  const total = summary?.unread ?? 0;
  return (
    <aside
      aria-label="주소록"
      className="flex min-h-0 flex-col border-b border-line md:border-r md:border-b-0"
    >
      <div className="sr-only md:not-sr-only md:px-4 md:pt-4 md:pb-2">
        <h1 className="text-base font-semibold text-fg">우편함</h1>
        {summary ? (
          <p className="mt-0.5 text-xs text-fg-muted">
            안 읽은 편지 {formatNumber(summary.unread)} · 연결된 에이전트 {formatNumber(summary.connected)}
          </p>
        ) : null}
      </div>
      <ul className="flex gap-1.5 overflow-x-auto px-3 py-2.5 md:min-h-0 md:flex-1 md:flex-col md:gap-0.5 md:overflow-x-visible md:overflow-y-auto md:px-2 md:py-1">
        <Row
          label="모든 편지"
          sub="누가 누구에게 보냈든 전부"
          face={
            <span aria-hidden className="hidden size-9 shrink-0 items-center justify-center rounded-full bg-notice-muted md:inline-flex">
              <Inbox className="size-4 text-notice" />
            </span>
          }
          unread={total}
          active={selected === null}
          onClick={() => onSelect(null)}
        />
        {agents.map((a) => (
          <Row
            key={a.name}
            label={displayName(a.name)}
            sub={agentLine(a)}
            face={
              <span className="hidden md:inline-flex">
                <AgentAvatar name={a.name} tone={tones.get(a.name)} />
              </span>
            }
            unread={a.unread}
            active={selected === a.name}
            onClick={() => onSelect(a.name)}
          />
        ))}
      </ul>
      <div className="flex flex-wrap gap-1.5 border-line px-3 pb-2.5 md:border-t md:p-3">
        <Button label="에이전트에 붙일 안내문" size="sm" icon={<FileText aria-hidden />} onClick={onHandoff} />
        {onRelease ? <Button label="버전 현황" size="sm" variant="ghost" icon={<RefreshCw aria-hidden />} onClick={onRelease} /> : null}
      </div>
    </aside>
  );
}
