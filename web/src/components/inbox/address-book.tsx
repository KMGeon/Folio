"use client";

import { FileText, Inbox, Plus, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isRegistered, type InboxAgent } from "@/lib/api/inbox";
import { displayName, lastSeen, type InboxSummary } from "@/lib/inbox/letters";
import { formatNumber, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AgentAvatar } from "./agent-avatar";

function UnreadCount({ count }: { count: number }) {
  if (!count) return null;
  return (
    <span
      aria-hidden
      className="ml-auto shrink-0 rounded-full bg-olive px-1.5 text-[11px] leading-[18px] font-semibold text-on-olive tabular-nums"
    >
      {formatNumber(count)}
    </span>
  );
}

type Mark = { badge: string; title: string };
const OFF: Mark = { badge: "꺼짐", title: "꺼짐" };
const LEFT: Mark = { badge: "이름만", title: "편지에만 남은 이름" };

/** Null for an agent that is on. */
function markOf(a: InboxAgent): Mark | undefined {
  return !isRegistered(a) ? LEFT : a.retired ? OFF : undefined;
}

function Row({
  label,
  sub,
  face,
  unread = 0,
  mark,
  active,
  onClick,
}: {
  label: string;
  sub: string;
  face: ReactNode;
  unread?: number;
  /** Why it reads no letters: a badge and quieter words instead of a number. */
  mark?: Mark;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <li className="shrink-0 md:shrink">
      <button
        type="button"
        aria-pressed={active}
        aria-label={mark ? `${label}, ${mark.title}` : unread ? `${label}, 안 읽은 편지 ${formatNumber(unread)}통` : label}
        onClick={onClick}
        className={cn(
          "flex w-full cursor-pointer items-center gap-2.5 rounded-md border px-3 py-1.5 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand md:border-transparent md:px-2.5 md:py-2",
          active
            ? "border-line-strong bg-raised text-fg md:border-transparent"
            : "border-line text-fg-muted hover:bg-raised/60 hover:text-fg",
        )}
      >
        {face}
        <span className="flex min-w-0 flex-col">
          <span className={cn("truncate text-sm whitespace-nowrap", active && "font-semibold", mark && !active ? "text-fg-faint" : "text-fg")}>{label}</span>
          <span className="hidden truncate text-xs text-fg-faint md:block">{sub}</span>
        </span>
        {mark ? <Badge className="ml-auto">{mark.badge}</Badge> : <UnreadCount count={unread} />}
      </button>
    </li>
  );
}

/** When it was last here, then what it does (or the program it runs in, until someone writes that). */
function agentLine(a: InboxAgent): string {
  if (a.is_me) return a.role || "folio를 쓰는 사람";
  if (!isRegistered(a)) return LEFT.title;
  const seen = lastSeen(a);
  const about = a.role || a.tool;
  return `${seen ? formatRelative(seen) : "접속 기록 없음"}${about ? ` · ${about}` : ""}`;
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
  onNewAgent,
  onRelease,
}: {
  agents: InboxAgent[];
  tones: Map<string, number>;
  summary: InboxSummary | null;
  selected: string | null;
  onSelect: (name: string | null) => void;
  onHandoff: () => void;
  onNewAgent: () => void;
  /** Opens the version status window; left out, the button is not shown. */
  onRelease?: () => void;
}) {
  const total = summary?.unread ?? 0;
  return (
    <aside
      aria-label="주소록"
      className="flex min-h-0 flex-col border-b border-line md:border-r md:border-b-0"
    >
      <h1 className="sr-only">우편함</h1>
      {summary ? (
        <p className="sr-only md:not-sr-only md:px-4 md:pt-3 md:pb-1.5 md:text-xs md:text-fg-muted">
          안 읽은 편지 {formatNumber(summary.unread)} · 연결된 에이전트 {formatNumber(summary.connected)}
        </p>
      ) : null}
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
              <span className={cn("hidden md:inline-flex", markOf(a) && "opacity-50 grayscale")}>
                <AgentAvatar name={a.name} tone={tones.get(a.name)} />
              </span>
            }
            unread={a.unread}
            mark={markOf(a)}
            active={selected === a.name}
            onClick={() => onSelect(a.name)}
          />
        ))}
      </ul>
      <div className="flex flex-wrap gap-1.5 border-line px-3 pb-2.5 md:border-t md:p-3">
        <Button variant="outline" size="sm" onClick={onNewAgent}>
          <Plus aria-hidden />
          새 에이전트
        </Button>
        <Button variant="outline" size="sm" onClick={onHandoff}>
          <FileText aria-hidden />
          에이전트에 붙일 안내문
        </Button>
        {onRelease ? <Button variant="ghost" size="sm" onClick={onRelease}>
          <RefreshCw aria-hidden />
          버전 현황
        </Button> : null}
      </div>
    </aside>
  );
}
