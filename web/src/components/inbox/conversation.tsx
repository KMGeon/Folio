"use client";

import { ArrowRight, Check, ChevronDown, ChevronUp, Inbox, Info } from "lucide-react";
import { useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FilterChip } from "@/components/app/filter-chip";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { isRegistered, type InboxAgent, type InboxMessage } from "@/lib/api/inbox";
import { displayName, isConnected, statusLabel, type InboxSummary } from "@/lib/inbox/letters";
import { dayLabel, isLong, isMine, clockTime, threadDays } from "@/lib/inbox/thread";
import { formatDateTime, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AgentAvatar } from "./agent-avatar";

/** How far from the bottom (px) still counts as reading the newest letters. */
const NEAR_BOTTOM = 96;

function Letter({
  m,
  tones,
  busy,
  onMarkRead,
}: {
  m: InboxMessage;
  tones: Map<string, number>;
  busy: boolean;
  onMarkRead: (id: number) => void;
}) {
  const mine = isMine(m);
  const long = isLong(m.body);
  const [open, setOpen] = useState(false);
  const unread = !m.read_at;
  return (
    <li className={cn("flex gap-2.5", mine && "flex-row-reverse")}>
      {mine ? null : <AgentAvatar name={m.from_agent} tone={tones.get(m.from_agent)} />}
      <div className={cn("flex max-w-[min(44rem,88%)] min-w-0 flex-col gap-1", mine ? "items-end" : "items-start")}>
        <div className="flex flex-wrap items-center gap-x-1.5 text-xs text-fg-muted">
          <span className="font-medium text-fg">{displayName(m.from_agent)}</span>
          <ArrowRight aria-label="에게" className="size-3 shrink-0 text-fg-faint" />
          <span>{displayName(m.to_agent)}</span>
          <time dateTime={m.created_at} title={formatDateTime(m.created_at)} className="text-fg-faint tabular-nums">
            {clockTime(m.created_at)}
          </time>
        </div>
        <div
          className={cn(
            "max-w-full rounded-lg border px-3.5 py-2.5 text-sm leading-relaxed text-fg",
            mine ? "rounded-tr-sm border-transparent bg-brand-muted" : "rounded-tl-sm bg-raised",
            !mine && (unread ? "border-brand/50" : "border-transparent"),
          )}
        >
          <p className={cn("break-words whitespace-pre-wrap", long && !open && "line-clamp-8")}>
            {m.body.trim() === "" ? "(빈 편지)" : m.body}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
          <span className={unread ? "font-medium text-brand" : "text-fg-faint"}>{statusLabel(m)}</span>
          {long ? (
            <button
              type="button"
              aria-expanded={open}
              aria-label={open ? "편지 접기" : "편지 전체 보기"}
              onClick={() => setOpen((v) => !v)}
              className="inline-flex cursor-pointer items-center gap-0.5 rounded px-1 text-fg-muted outline-none hover:text-fg focus-visible:ring-2 focus-visible:ring-brand"
            >
              {open ? <ChevronUp aria-hidden className="size-3.5" /> : <ChevronDown aria-hidden className="size-3.5" />}
              {open ? "접기" : "펼치기"}
            </button>
          ) : null}
          {unread ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onMarkRead(m.id)}
              className="inline-flex cursor-pointer items-center gap-0.5 rounded px-1 text-fg-muted outline-none hover:text-fg focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-wait disabled:opacity-60"
            >
              <Check aria-hidden className="size-3.5" />
              {busy ? "표시하는 중" : "읽음으로 표시"}
            </button>
          ) : null}
        </div>
      </div>
    </li>
  );
}

export type ThreadState =
  | { status: "loading" }
  | { status: "error"; error: unknown; onRetry: () => void }
  | { status: "ready"; letters: InboxMessage[]; hasMore: boolean; loadingMore: boolean; onLoadMore: () => void };

/**
 * The right side: who the conversation is with, its letters oldest first with a line per
 * day (the newest at the bottom), and the box to write in. "자세히" opens the agent's
 * numbers, role and webhook above the letters. Give it a `key` per agent, so the filter,
 * the open details and the place in the thread start fresh for each conversation.
 */
export function Conversation({
  agent,
  tones,
  summary,
  agentCount,
  thread,
  now,
  busyIds,
  onMarkRead,
  details,
}: {
  /** The agent picked in the address book; undefined for "모든 편지". */
  agent: InboxAgent | undefined;
  tones: Map<string, number>;
  summary: InboxSummary | null;
  agentCount: number;
  thread: ThreadState;
  /** For "오늘" and "어제": the time of the last read, so a screen left open moves on with the poll. */
  now: Date;
  busyIds: ReadonlySet<number>;
  onMarkRead: (id: number) => void;
  /** The agent's details, shown when "자세히" is open; `close` folds them again. */
  details: (close: () => void) => ReactNode;
}) {
  const [onlyUnread, setOnlyUnread] = useState(false);
  const [showDetails, setShowDetails] = useState(false);
  const detailsId = useId();
  const name = agent ? displayName(agent.name) : "모든 편지";

  const letters = thread.status === "ready" ? thread.letters : null;
  const days = useMemo(() => (letters ? threadDays(letters, onlyUnread) : []), [letters, onlyUnread]);

  // Keep the newest letters in view: jump to the bottom when the conversation changes, and
  // when a letter arrives while the reader is at the bottom. Older letters loaded at the top
  // keep the reader's place.
  const scroller = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const last = useRef<{ key: string; newest?: number; oldest?: number; height: number } | null>(null);
  const key = `${agent?.name ?? ""}\u0000${onlyUnread}`;
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el || !letters) return;
    const newest = letters[0]?.id;
    const oldest = letters[letters.length - 1]?.id;
    const prev = last.current;
    // A letter the user just sent is always brought into view, even when reading older ones.
    const sentByMe = newest !== prev?.newest && letters[0] !== undefined && isMine(letters[0]);
    if (!prev || prev.key !== key || (newest !== prev.newest && (nearBottom.current || sentByMe))) {
      el.scrollTop = el.scrollHeight;
      nearBottom.current = true;
    } else if (oldest !== prev.oldest && newest === prev.newest) {
      el.scrollTop += el.scrollHeight - prev.height;
    }
    last.current = { key, newest, oldest, height: el.scrollHeight };
  }, [key, letters]);

  let subtitle: string;
  if (!agent)
    subtitle = `에이전트 ${formatNumber(agentCount)}명${summary ? ` · 안 읽은 편지 ${formatNumber(summary.unread)}통` : ""}`;
  else if (agent.is_me) subtitle = "나에게 온 편지와 내가 쓴 편지";
  else if (!isRegistered(agent)) subtitle = "편지에만 남은 이름입니다. 자세히에서 이 이름으로 에이전트를 만들 수 있습니다";
  else if (agent.retired) subtitle = "꺼 둔 에이전트입니다. 자세히에서 다시 켤 수 있습니다";
  else if (!isConnected(agent)) subtitle = "접속 기록이 없습니다. 프로그램의 설정에 이 이름을 넣으면 연결됩니다";
  else subtitle = agent.role || "하는 일을 아직 적지 않았습니다";

  let body: ReactNode;
  if (thread.status === "loading") body = <LoadingState />;
  else if (thread.status === "error") body = <ErrorState error={thread.error} onRetry={thread.onRetry} />;
  else if (days.length === 0)
    body = onlyUnread ? (
      <EmptyState title="안 읽은 편지가 없습니다" description="'안 읽은 것만'을 끄면 모든 편지가 보입니다." />
    ) : (
      <EmptyState
        title={agent ? `${name}와 오간 편지가 없습니다` : "아직 편지가 없습니다"}
        description="에이전트끼리 편지를 주고받으면 여기에 쌓입니다. 에이전트를 연결하려면 '에이전트에 붙일 안내문'으로 시작하세요."
      />
    );
  else
    body = (
      <div className="flex flex-col gap-5">
        {thread.hasMore ? (
          <div className="flex justify-center">
            <Button
              variant="outline"
              size="sm"
              disabled={thread.loadingMore}
              onClick={thread.onLoadMore}
            >
              {thread.loadingMore ? "불러오는 중입니다" : "이전 편지 더 보기"}
            </Button>
          </div>
        ) : null}
        {days.map((d) => {
          const label = dayLabel(d.day, now);
          return (
            <div key={d.day} role="group" aria-labelledby={`${detailsId}-${d.day}`} className="flex flex-col gap-4">
              <h3 id={`${detailsId}-${d.day}`} className="flex items-center gap-3 text-xs text-fg-faint">
                <span aria-hidden className="h-px flex-1 bg-line" />
                {label}
                <span aria-hidden className="h-px flex-1 bg-line" />
              </h3>
              <ol className="flex flex-col gap-4">
                {d.letters.map((m) => (
                  <Letter key={m.id} m={m} tones={tones} busy={busyIds.has(m.id)} onMarkRead={onMarkRead} />
                ))}
              </ol>
            </div>
          );
        })}
      </div>
    );

  return (
    <section aria-label={`${name} 대화`} className="flex min-h-0 min-w-0 flex-col">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-4 py-3">
        {agent ? (
          <AgentAvatar name={agent.name} tone={tones.get(agent.name)} />
        ) : (
          <span aria-hidden className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-notice-muted">
            <Inbox className="size-4 text-notice" />
          </span>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="truncate text-sm font-semibold text-fg">{name}</h2>
          <p className="truncate text-xs text-fg-muted">{subtitle}</p>
        </div>
        <div className="flex items-center gap-1.5">
          {agent && !agent.is_me ? (
            <Badge>{!isRegistered(agent) ? "이름만" : agent.retired ? "꺼짐" : agent.webhook ? "웹훅 켜짐" : "웹훅 꺼짐"}</Badge>
          ) : null}
          <FilterChip label="안 읽은 것만" active={onlyUnread} onClick={() => setOnlyUnread((v) => !v)} />
          {agent ? (
            <Button
              variant="outline"
              size="sm"
              aria-expanded={showDetails}
              aria-controls={detailsId}
              onClick={() => setShowDetails((v) => !v)}
            >
              <Info aria-hidden />
              자세히
            </Button>
          ) : null}
        </div>
      </header>
      {agent && showDetails ? (
        <div id={detailsId} className="max-h-[45%] shrink-0 overflow-y-auto border-b border-line p-3 md:max-h-[55%]">
          {details(() => setShowDetails(false))}
        </div>
      ) : null}
      <div
        ref={scroller}
        onScroll={(e) => {
          const el = e.currentTarget;
          nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
        }}
        className="min-h-0 flex-1 overflow-y-auto px-3 py-4 md:px-5"
      >
        {body}
      </div>
    </section>
  );
}
