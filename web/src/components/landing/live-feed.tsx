"use client";

import { Check } from "lucide-react";
import { useEffect, useState } from "react";

import { DomainDot } from "@/components/app/domain-tone";
import { DOMAIN_LABELS } from "@/lib/format";
import { FEED_MEMORIES, type FeedMemory } from "@/lib/landing/samples";

import { useMotionAllowed } from "./hooks";

/** Rows kept on screen; the oldest fades out under the card's bottom mask. */
const KEEP = 5;
/** Milliseconds per typed character. */
const TYPE_MS = 32;
/** Pause after a memory is fully typed, before the next one arrives. */
const GAP_MS = 1500;
/** The feed starts empty and waits for the page's opening to finish. */
export const FEED_START_MS = 2600;

type Row = { key: number; memory: FeedMemory };

/** The first `KEEP` memories, for visitors who asked for less motion. */
const STILL: Row[] = FEED_MEMORIES.slice(0, KEEP).map((memory, key) => ({ key, memory }));

/**
 * A live-looking feed of made-up memories: it starts empty, then agents
 * "write" one memory after another, typed out letter by letter, newest on
 * top, in an endless loop over `FEED_MEMORIES`. Never shows real data. With
 * less motion asked for it shows a still list instead.
 */
export function LiveFeed({ start = FEED_START_MS }: { start?: number }) {
  const motion = useMotionAllowed();
  const [rows, setRows] = useState<Row[]>([]);
  const [typed, setTyped] = useState(0);

  useEffect(() => {
    if (!motion) return;
    let next = 0;
    let timer = 0;
    const type = (length: number, done: number) => {
      if (done >= length) {
        timer = window.setTimeout(arrive, GAP_MS);
        return;
      }
      timer = window.setTimeout(() => {
        setTyped(done + 1);
        type(length, done + 1);
      }, TYPE_MS);
    };
    const arrive = () => {
      const memory = FEED_MEMORIES[next % FEED_MEMORIES.length];
      const key = next++;
      setRows((current) => [{ key, memory }, ...current].slice(0, KEEP));
      setTyped(0);
      type(memory.text.length, 0);
    };
    timer = window.setTimeout(arrive, start);
    return () => window.clearTimeout(timer);
  }, [motion, start]);

  const shown = motion ? rows : STILL;
  const written = motion ? Math.max(0, rows.at(0)?.key ?? -1) + 1 : STILL.length;
  const agents = new Set(shown.map((row) => row.memory.agent)).size;

  return (
    <div className="w-full max-w-[360px] rounded-2xl border border-line bg-white/[0.04] p-4 sm:p-5 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.8)] backdrop-blur-md">
      <div className="flex items-center gap-2 text-[11px] text-fg-muted">
        <span aria-hidden className="live-dot" />
        <span id="live-feed" className="tracking-[0.12em]">
          실시간 기억 (예시)
        </span>
        <span className="ml-auto font-mono tabular-nums">
          {written}개 · 에이전트 {agents}
        </span>
      </div>

      <ol aria-labelledby="live-feed" className="feed-mask mt-4 h-[188px] space-y-2 overflow-hidden lg:h-auto lg:min-h-[300px] lg:overflow-visible">
        {shown.length === 0 ? (
          <li className="flex items-center gap-2 px-1 py-3 text-xs text-fg-muted">
            <span aria-hidden className="feed-wait" />
            에이전트를 기다리는 중
          </li>
        ) : null}
        {shown.map((row, i) => {
          const typing = motion && i === 0 && typed < row.memory.text.length;
          return (
            <li key={row.key} className="feed-row">
              <div className="min-h-0">
                <div className="flex items-start gap-3 rounded-xl border border-white/[0.06] bg-white/[0.03] px-3 py-2.5">
                  <DomainDot domain={row.memory.domain} className="mt-1.5 size-1.5" />
                  <div className="min-w-0 flex-1">
                    <p className="text-[13px] leading-snug">
                      {typing ? row.memory.text.slice(0, typed) : row.memory.text}
                      {typing ? <span aria-hidden className="caret" /> : null}
                    </p>
                    <p className="mt-1 flex items-center gap-1.5 text-[11px] text-fg-muted">
                      <span className="font-mono">{row.memory.agent}</span>
                      <span aria-hidden>·</span>
                      <span>
                        {row.memory.project} · {DOMAIN_LABELS[row.memory.domain]}
                      </span>
                    </p>
                  </div>
                  <span className="mt-0.5 shrink-0 text-[11px] text-fg-muted">
                    {typing ? (
                      "쓰는 중"
                    ) : (
                      <span className="saved flex items-center gap-1 text-brand">
                        <Check aria-hidden className="size-3" />
                        저장
                      </span>
                    )}
                  </span>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
