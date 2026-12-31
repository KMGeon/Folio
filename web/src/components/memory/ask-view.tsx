"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { PixelIcon } from "@/components/app/pixel-icon";
import { PixelPicture } from "@/components/app/pixel-picture";
import { ErrorState, MessageCard } from "@/components/app/states";
import { TextField } from "@/components/app/text-field";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { useMe } from "@/lib/api/me";
import { QUESTION_MAX, useAsk, useAskSuggestions, type Answer, type AskSource } from "@/lib/api/memory";
import { calendarDay, dayLabel } from "@/lib/format";

import { pageHref } from "./labels";

/**
 * Ask the memories: a question in, one sentence out, with the memories it came from. There is no list
 * here on purpose; a single memory opens from a source, and the notes are listed on the pages screen.
 * The question lives in the address, so the caller decides what asking means.
 */
export function AskView({
  question,
  profile,
  onAsk,
}: {
  question?: string;
  /** Undefined: the account's own profile. */
  profile?: string;
  onAsk: (question: string) => void;
}) {
  const asked = useAsk(question, profile);
  // The address stays the same when the same thing is asked twice, so that one has to ask by itself.
  const ask = (next: string) => (next === question ? void asked.refetch() : onAsk(next));

  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-6 pt-4 md:pt-10">
      {question ? (
        <section aria-label="답" aria-live="polite" aria-busy={asked.isFetching} className="flex flex-col gap-2">
          <p className="text-[13px] text-fg-muted wrap-anywhere">{question}</p>
          {asked.isFetching ? (
            <Reading />
          ) : asked.isError ? (
            <Failed error={asked.error} onRetry={() => void asked.refetch()} />
          ) : asked.data ? (
            <Told answer={asked.data} />
          ) : null}
        </section>
      ) : (
        <h2 className={BIG}>무엇이 궁금하세요?</h2>
      )}
      <div className="flex flex-col gap-3">
        <AskForm key={question ?? ""} again={!!question} busy={asked.isFetching} onAsk={ask} />
        <Suggestions profile={profile} except={question} onAsk={ask} />
      </div>
    </div>
  );
}

const BIG = "font-pixel text-2xl leading-9 font-bold wrap-anywhere";

function AskForm({ again, busy, onAsk }: { again: boolean; busy: boolean; onAsk: (question: string) => void }) {
  const [text, setText] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const next = text.trim();
    if (next) onAsk(next);
  };
  return (
    <form role="search" aria-label="기억에 물어보기" onSubmit={submit} className="flex items-center gap-2">
      <TextField
        label="물어볼 것"
        hideLabel
        value={text}
        maxLength={QUESTION_MAX}
        placeholder={again ? "다른 것도 물어보세요" : "예: 배포는 어떻게 되돌리지?"}
        onChange={setText}
        className="h-12 px-4 text-[15px]"
      />
      <Button type="submit" disabled={busy || !text.trim()} className="h-12 px-5">
        묻기
      </Button>
    </form>
  );
}

function Suggestions({ profile, except, onAsk }: { profile?: string; except?: string; onAsk: (question: string) => void }) {
  const suggestions = useAskSuggestions(profile);
  // Making them takes the AI a few seconds the first time: the room is kept so nothing jumps.
  if (suggestions.isPending) {
    return (
      <div aria-hidden className={GRID}>
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-12" />
        ))}
      </div>
    );
  }
  const questions = (suggestions.data ?? []).filter((q) => q !== except);
  if (!questions.length) return null;
  return (
    <ul aria-label="추천 질문" className={GRID}>
      {questions.map((q) => (
        <li key={q} className="flex">
          <button
            type="button"
            onClick={() => onAsk(q)}
            className="min-h-12 w-full cursor-pointer rounded-lg border border-line bg-surface px-4 py-3 text-left text-[15px] leading-[22px] outline-none transition-colors wrap-anywhere hover:bg-raised focus-visible:ring-2 focus-visible:ring-brand"
          >
            {q}
          </button>
        </li>
      ))}
    </ul>
  );
}

const GRID = "grid gap-3 sm:grid-cols-2";

function Reading() {
  return (
    <div role="status" className="flex flex-col gap-2 py-2">
      <PixelPicture name="loading" className="h-12 w-20" />
      <p className="text-[15px]">기억을 찾아 읽고 있습니다</p>
    </div>
  );
}

/** 503 is memory's answer when nobody has picked an AI yet: that is something to set up, not to retry. */
function Failed({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const me = useMe();
  if (!(error instanceof ApiError && error.status === 503)) {
    return <ErrorState error={error} onRetry={onRetry} title="답을 만들지 못했습니다" />;
  }
  const manages = me?.role === "admin" || me?.role === "master";
  return (
    <div role="alert">
      <MessageCard
        icon={<PixelPicture name="trouble" className="h-12 w-32" />}
        title="답할 AI가 아직 없습니다"
        description={error.detail}
        action={
          manages ? (
            <Button asChild variant="outline" size="sm">
              <Link href="/settings">AI 설정 열기</Link>
            </Button>
          ) : null
        }
      />
    </div>
  );
}

function Told({ answer: a }: { answer: Answer }) {
  if (!a.found) {
    return (
      <>
        <h2 className={BIG}>기억에 없습니다</h2>
        <p className={DETAIL}>적어 둔 기억에서 답을 찾지 못했습니다. {a.near.length ? "가까운 주제를 열어 보거나 다르게 물어보세요." : "다르게 물어보세요."}</p>
        <Sources title="가까운 주제" sources={a.near} />
      </>
    );
  }
  return (
    <>
      <h2 className={BIG}>{a.answer}</h2>
      {a.detail ? <p className={DETAIL}>{a.detail}</p> : null}
      <Sources title="근거" sources={a.sources} />
    </>
  );
}

const DETAIL = "text-[15px] leading-[26px] text-fg-muted whitespace-pre-line wrap-anywhere";

function Sources({ title, sources }: { title: string; sources: AskSource[] }) {
  if (!sources.length) return null;
  const now = new Date();
  return (
    <div className="mt-2 flex flex-col gap-1.5">
      <p className="text-[12px] text-fg-muted">{title}</p>
      <ul aria-label={title} className="divide-y divide-line rounded-lg border border-line bg-surface">
        {sources.map((s) => (
          <li key={s.id}>
            <Link
              href={sourceHref(s)}
              className="flex h-10 items-center gap-3 px-3 text-sm outline-none transition-colors hover:bg-raised focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-inset"
            >
              <PixelIcon name={s.page ? "book" : "acorn"} />
              <span className="min-w-0 flex-1 truncate">{s.title || s.text}</span>
              {s.date ? <span className="shrink-0 text-[12px] text-fg-muted tabular-nums">{dayLabel(calendarDay(s.date), now)}</span> : null}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function sourceHref(s: AskSource): string {
  const [type, slug] = s.page?.split("/", 2) ?? [];
  return type && slug ? pageHref(type, slug, s.profile) : `/memories?id=${s.source_id}`;
}
