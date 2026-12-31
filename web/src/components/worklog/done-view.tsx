"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { CopyButton } from "@/components/app/copy-button";
import { Segmented } from "@/components/app/segmented";
import { StaleNotice } from "@/components/app/stale-notice";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { TextAreaField } from "@/components/app/text-field";
import { Button } from "@/components/ui/button";
import { makeWorklog, memoryKeys, useWorklogDay, useWorklogWeek, type WorklogDay } from "@/lib/api/memory";
import { PROFILE_PARAM } from "@/lib/profile-param";
import { dayText, dayTitle, mondayOf, shiftDay, weekTitle } from "@/lib/worklog-text";

import { DayView } from "./day-view";
import { WeekView } from "./week-view";

type View = "day" | "week";
type Address = { view: View; day: string | null; open: string | null };

const isDay = (raw: string | null) => raw !== null && /^\d{4}-\d{2}-\d{2}$/.test(raw) && !Number.isNaN(Date.parse(raw));

/** `day` is left out for today and `view` for a day, so the plain address is always today. */
function toSearch({ view, day, open }: Address, profile: string | undefined): string {
  const out = new URLSearchParams();
  if (view === "week") out.set("view", view);
  if (profile) out.set(PROFILE_PARAM, profile);
  if (day) out.set("day", day);
  if (open !== null) out.set("open", open);
  const s = out.toString();
  return `/done${s ? `?${s}` : ""}`;
}

/**
 * 한 일: what was done, a day or a week at a time, written down by the AI from the conversations.
 * The view, the day and the open row live in the address, so going back works and a day can be linked to.
 */
export function DoneView() {
  const search = useSearchParams();
  const view: View = search.get("view") === "week" ? "week" : "day";
  const raw = search.get("day");
  const asked = isDay(raw) ? raw : null;
  const open = search.get("open");
  const profile = search.get(PROFILE_PARAM) || undefined;

  const day = useWorklogDay(asked, profile, view === "day");
  const week = useWorklogWeek(asked, profile, view === "week");
  // The day asked for is held in the address: "today" is another day after four in the morning.
  const hold = (on: string) => window.history.replaceState(null, "", toSearch({ view, day: on, open }, profile));
  const make = useMaking(day.data, asked, profile, hold);
  const query = view === "day" ? day : week;
  // While another day is read, the last answer still tells which day is the last one.
  const [lastToday, setLastToday] = useState<string | null>(null);
  const today = query.data?.today ?? lastToday;
  if (today !== lastToday) setLastToday(today);
  const shown = (view === "day" ? day.data?.day : null) ?? asked ?? today;

  // The browser's own history: nothing has to be fetched for a new address, and Next.js follows it.
  const go = (next: Partial<Address>) => window.history.pushState(null, "", toSearch({ view, day: asked, open: null, ...next }, profile));
  const onOpen = (key: string | null) => window.history.replaceState(null, "", toSearch({ view, day: asked, open: key }, profile));
  const turn = (n: number) => {
    if (!shown) return;
    const to = shiftDay(shown, view === "day" ? n : n * 7);
    go({ day: today && to >= today ? null : to });
  };
  const isLast = !shown || !today || (view === "day" ? shown >= today : mondayOf(shown) >= mondayOf(today));
  const title = !shown ? (view === "day" ? "오늘" : "이번 주") : view === "day" ? dayTitle(shown, today ?? shown) : weekTitle(mondayOf(shown), today ?? shown);

  return (
    <>
      <header className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        <Segmented<View>
          label="보기"
          size="default"
          value={view}
          onChange={(next) => go({ view: next })}
          options={[
            { value: "day", label: "하루" },
            { value: "week", label: "주" },
          ]}
        />
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon" aria-label={view === "day" ? "전날" : "지난주"} disabled={!shown} onClick={() => turn(-1)}>
            <ChevronLeft aria-hidden />
          </Button>
          <h1 className="px-1.5 font-pixel text-[18px] leading-6 font-bold tracking-normal whitespace-nowrap">{title}</h1>
          <Button variant="outline" size="icon" aria-label={view === "day" ? "다음 날" : "다음 주"} disabled={isLast} onClick={() => turn(1)}>
            <ChevronRight aria-hidden />
          </Button>
        </div>
        {view === "day" && day.data?.entries.length ? <CopyDay key={dayText(day.data)} text={dayText(day.data)} /> : null}
      </header>
      {query.isPending ? (
        <LoadingState />
      ) : !query.data ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <>
          {query.isError ? <StaleNotice error={query.error} onRetry={() => void query.refetch()} /> : null}
          {view === "day" && day.data ? <DayView data={day.data} open={open} onOpen={onOpen} {...make} /> : null}
          {view === "week" && week.data ? (
            <WeekView data={week.data} open={open} onOpen={onOpen} hrefOf={(on, key) => toSearch({ view: "day", day: on, open: key ?? null }, profile)} />
          ) : null}
        </>
      )}
    </>
  );
}

/** The day as text, for the clipboard. A browser gives none to a page over plain http: then the text is there to copy by hand. */
function CopyDay({ text }: { text: string }) {
  const [byHand, setByHand] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const select = () => {
    flushSync(() => setByHand(true));
    box.current?.focus();
    box.current?.select();
  };
  return (
    <>
      {/* The words about the copy come before the button, so it stays under the pointer. */}
      <div className="min-[521px]:ml-auto min-[521px]:[&>span]:flex-row-reverse">
        <CopyButton text={text} label="글로 복사" onFail={select} />
      </div>
      {byHand ? (
        <div className="basis-full">
          <TextAreaField ref={box} label="복사할 글" readOnly value={text} onChange={() => {}} className="max-h-72 text-[13px]" />
        </div>
      ) : null}
    </>
  );
}

type Ask = { day: string; profile?: string; asked: string | null };
const ASKING = ["worklog", "make"];
const isSame = (a: Ask | undefined, b: Omit<Ask, "asked">) => a?.day === b.day && a.profile === b.profile;

/**
 * Asks the server to make the day on show: when a person presses the button, and by itself for a day
 * that is due (`state.is_due`: today, with new talk). That one costs an AI call, so it is made once for each day
 * and profile while the screen is open, however often the screen is drawn. `hold` keeps a day asked for by hand on show.
 */
function useMaking(data: WorklogDay | undefined, asked: string | null, profile: string | undefined, hold: (day: string) => void) {
  const client = useQueryClient();
  const make = useMutation({
    mutationKey: ASKING,
    mutationFn: ({ day, profile }: Ask) => makeWorklog(day, profile),
    onSuccess: async (answer, { asked, profile }) => {
      const queryKey = memoryKeys.worklogDay(asked, profile);
      // A reading begun before the question must not land on top of its answer.
      await client.cancelQueries({ queryKey });
      client.setQueryData(queryKey, answer);
    },
  });
  const { mutate } = make;

  const done = useRef(new Set<string>());
  useEffect(() => {
    const once = done.current;
    // Leaving the screen only hides it (Next.js keeps it), and coming back opens it anew.
    return () => once.clear();
  }, []);

  const due = data?.state.is_due ? data.day : null;
  useEffect(() => {
    if (!due) return;
    const key = `${due} ${profile ?? ""}`;
    if (done.current.has(key)) return;
    done.current.add(key);
    // Drawn anew while the question is still on its way: it is the same question.
    if (client.isMutating({ mutationKey: ASKING, predicate: (m) => isSame(m.state.variables as Ask | undefined, { day: due, profile }) })) return;
    mutate({ day: due, profile, asked });
  }, [due, profile, asked, client, mutate]);

  const isMine = data !== undefined && isSame(make.variables, { day: data.day, profile });
  return {
    isAsking: isMine && make.isPending,
    problem: isMine && make.isError ? errorMessage(make.error) : null,
    onMake: () => {
      if (!data) return;
      const { day } = data;
      if (asked === null) {
        client.setQueryData(memoryKeys.worklogDay(day, profile), data);
        hold(day);
      }
      mutate({ day, profile, asked: day });
    },
  };
}
