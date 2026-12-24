"use client";

import { Button } from "@astryxdesign/core/Button";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Plus, RefreshCw, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import {
  STANDUP_SECTIONS,
  generateStandup,
  memoryKeys,
  saveStandup,
  useStandup,
  type Standup,
  type StandupBody,
  type StandupItem,
  type StandupSection,
} from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { timeZone } from "@/lib/time-zone";

const SECTION: Record<StandupSection, { title: string; dot: string; empty: string; add: string }> = {
  yesterday: { title: "어제 한 일", dot: "bg-olive", empty: "어제 남은 기억이 없습니다", add: "항목 추가" },
  today: { title: "오늘 할 일", dot: "bg-notice", empty: "아직 정한 일이 없습니다", add: "항목 추가" },
  blockers: { title: "막힌 일", dot: "bg-danger", empty: "막힌 일이 없습니다", add: "진행을 막는 문제 입력" },
};

/** "12월 21일" for a `YYYY-MM-DD` day. */
function dayLabel(day: string): string {
  const [, m, d] = day.split("-").map(Number);
  return `${m}월 ${d}일`;
}

/** "오전 9:02", the server's time zone. */
function clock(at: string): string {
  return new Date(at).toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit", timeZone: timeZone() });
}

/** The standup as plain text, ready to paste into a chat. */
export function standupText(st: Standup): string {
  const lines = [`[${dayLabel(st.day)} 스탠드업]`];
  for (const key of STANDUP_SECTIONS) {
    lines.push("", SECTION[key].title);
    const items = st[key];
    if (items.length === 0) lines.push("- 없음");
    for (const it of items) lines.push(`- ${it.text}`);
  }
  return lines.join("\n");
}

const bodyOf = (st: Standup): StandupBody => ({ yesterday: st.yesterday, today: st.today, blockers: st.blockers });

/**
 * 오늘 스탠드업: yesterday's done work, today's plan and what is stuck, written by the AI from the
 * notes agents left. The first visit of the day writes it; 다시 생성 writes it again. Lines can be
 * added and removed by hand, each line links to the notes it came from.
 */
export function StandupPanel({ day }: { day: string }) {
  const queryClient = useQueryClient();
  const standup = useStandup(day);
  const st = standup.data?.standup ?? null;
  const [copied, setCopied] = useState(false);

  const put = (data: { standup: Standup | null }) => queryClient.setQueryData(memoryKeys.standup(day), { day, ...data });
  const generate = useMutation({
    mutationFn: () => generateStandup(day),
    onSuccess: put,
    onError: (e) => notify.error(errorMessage(e)),
  });
  const save = useMutation({
    mutationFn: (body: StandupBody) => saveStandup(day, body),
    onSuccess: put,
    onError: (e) => notify.error(errorMessage(e)),
  });

  // The first visit of the day writes it, once.
  const asked = useRef(false);
  useEffect(() => {
    if (standup.isSuccess && st === null && !asked.current) {
      asked.current = true;
      generate.mutate();
    }
  }, [standup.isSuccess, st, generate]);

  const change = (key: StandupSection, items: StandupItem[]) => {
    if (st) save.mutate({ ...bodyOf(st), [key]: items });
  };

  const copy = async () => {
    if (!st) return;
    try {
      await navigator.clipboard.writeText(standupText(st));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      notify.error("복사하지 못했습니다");
    }
  };

  const busy = generate.isPending || save.isPending;
  const meta = generate.isPending
    ? "어제와 오늘 기억을 읽고 쓰는 중입니다…"
    : st
      ? `기억 ${formatNumber(st.episodes_read)}개를 읽고 ${clock(st.generated_at)}에 만들었습니다${st.edited_at ? ` · ${clock(st.edited_at)}에 고침` : ""}`
      : standup.isError
        ? "스탠드업을 불러오지 못했습니다"
        : "불러오는 중입니다";

  return (
    <section aria-label="오늘 스탠드업" className="overflow-hidden rounded-xl border border-line bg-surface">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold">오늘, {dayLabel(day)} 스탠드업</h2>
          <p role="status" className={cn("mt-0.5 text-[12px]", standup.isError ? "text-danger" : "text-fg-muted")}>
            {meta}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button
            size="sm"
            variant="primary"
            label={copied ? "복사했습니다" : "스탠드업 업데이트 복사"}
            icon={copied ? <Check aria-hidden /> : <Copy aria-hidden />}
            isDisabled={!st}
            onClick={() => void copy()}
          />
          <Button
            size="sm"
            label={st ? "다시 생성" : "만들기"}
            icon={<RefreshCw aria-hidden className={cn(generate.isPending && "animate-spin")} />}
            isDisabled={busy || standup.isPending}
            onClick={() => generate.mutate()}
          />
        </div>
      </header>
      <div className="grid md:grid-cols-[1.15fr_1fr_0.85fr]">
        {STANDUP_SECTIONS.map((key) => (
          <Column
            key={key}
            section={key}
            items={st?.[key] ?? []}
            ready={st !== null}
            busy={busy}
            onChange={(items) => change(key, items)}
          />
        ))}
      </div>
    </section>
  );
}

function Column({
  section,
  items,
  ready,
  busy,
  onChange,
}: {
  section: StandupSection;
  items: StandupItem[];
  ready: boolean;
  busy: boolean;
  onChange: (items: StandupItem[]) => void;
}) {
  const info = SECTION[section];
  const [adding, setAdding] = useState(false);
  const [text, setText] = useState("");

  const add = (e: FormEvent) => {
    e.preventDefault();
    const line = text.trim();
    if (!line) return;
    onChange([...items, { text: line, tags: [], episode_ids: [] }]);
    setText("");
    setAdding(false);
  };

  return (
    <div
      role="group"
      aria-label={info.title}
      className={cn(
        "flex min-w-0 flex-col border-line px-5 py-4 not-last:border-b md:not-last:border-r md:not-last:border-b-0",
        section === "blockers" && "bg-danger-muted/40",
      )}
    >
      <h3 className="mb-2 flex items-center gap-2 text-[13px] font-semibold">
        <span aria-hidden className={cn("size-2 rounded-full", info.dot)} />
        {info.title}
        {ready ? <span className="font-normal text-fg-faint tabular-nums">{formatNumber(items.length)}</span> : null}
      </h3>
      {ready && items.length === 0 ? <p className="py-2 text-[13px] text-fg-faint">{info.empty}</p> : null}
      <ul aria-label={info.title} className="flex flex-col divide-y divide-dashed divide-line">
        {items.map((it, i) => (
          <li key={`${i}-${it.text}`} className="group flex gap-2 py-2.5">
            <div className="min-w-0 flex-1">
              <p className="text-sm leading-relaxed">{it.text}</p>
              <Evidence item={it} />
            </div>
            <button
              type="button"
              aria-label={`${info.title}에서 빼기: ${it.text}`}
              disabled={busy}
              onClick={() => onChange(items.filter((_, j) => j !== i))}
              className="h-6 shrink-0 rounded p-1 text-fg-faint opacity-0 group-hover:opacity-100 hover:bg-raised hover:text-fg focus-visible:opacity-100"
            >
              <X className="size-3.5" />
            </button>
          </li>
        ))}
      </ul>
      {!ready ? null : adding ? (
        <form onSubmit={add} className="mt-2 flex gap-2">
          <input
            autoFocus
            aria-label={`${info.title} 새 항목`}
            value={text}
            maxLength={300}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setAdding(false)}
            placeholder="한 줄로 적고 Enter"
            className="min-w-0 flex-1 rounded-[5px] border border-line bg-surface px-2.5 py-1.5 text-sm outline-none focus:border-line-strong"
          />
          <Button size="sm" label="넣기" type="submit" isDisabled={busy || !text.trim()} />
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setAdding(true)}
          disabled={busy}
          className="mt-2 inline-flex items-center gap-1.5 self-start text-[13px] text-fg-muted hover:text-fg"
        >
          <Plus aria-hidden className="size-3.5" />
          {info.add}
        </button>
      )}
    </div>
  );
}

/** Evidence labels, and a door to the first note the line came from. */
function Evidence({ item }: { item: StandupItem }) {
  const tags = item.tags ?? [];
  const ids = item.episode_ids ?? [];
  if (!tags.length && !ids.length) return null;
  return (
    <p className="mt-1.5 flex flex-wrap gap-1">
      {tags.map((t) => (
        <span key={t} className="rounded-sm bg-raised px-1.5 py-px text-[11px] text-fg-muted">
          {t}
        </span>
      ))}
      {ids.length ? (
        <Link
          href={`/memories?id=${ids[0]}`}
          className="rounded-sm bg-raised px-1.5 py-px text-[11px] text-fg-muted underline-offset-2 hover:text-fg hover:underline"
        >
          기억 {formatNumber(ids.length)}
        </Link>
      ) : null}
    </p>
  );
}
