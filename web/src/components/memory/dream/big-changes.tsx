"use client";

import Link from "next/link";
import { Fragment } from "react";

import { Badge } from "@/components/ui/badge";
import { useDreamCards, type DreamCard, type DreamPageRef } from "@/lib/api/dream";
import { clockTime, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { cardKindLabel, pageHref } from "../labels";
import { DayList, Rows, ROW_TIME, TEXT_LINK } from "./day-list";
import { WaitingCards } from "./waiting-cards";

/** Pages merged, split, renamed or made shared, and why. Cards that wait for an answer come first. */
export function BigChanges() {
  const days = useDreamCards();
  return (
    <div className="flex flex-col gap-4">
      <WaitingCards />
      <DayList
        query={days}
        empty={{ title: "아직 큰 변경이 없습니다", description: "드림이 페이지를 합치거나 나누거나 이름을 바꾸면 까닭과 함께 여기에 나옵니다." }}
        note={(d) => `${formatNumber(d.cards.length)}건`}
      >
        {(day) => (
          <Rows label={`${day.day}의 큰 변경`}>
            {day.cards.map((c) => (
              <Row key={c.id} card={c} />
            ))}
          </Rows>
        )}
      </DayList>
    </div>
  );
}

function Row({ card }: { card: DreamCard }) {
  return (
    <li className="grid min-h-10 grid-cols-[minmax(0,1fr)_40px] items-center gap-x-2.5 gap-y-1 px-4 py-2 text-[13px] @2xl:grid-cols-[100px_minmax(0,1fr)_minmax(0,1fr)_40px]">
      <Badge variant="info">{cardKindLabel(card.kind)}</Badge>
      <span className="col-span-2 min-w-0 font-semibold wrap-anywhere @2xl:col-span-1">
        {/* Made shared: the name stays, so there is no "before" to show. */}
        {card.kind === "promote_shared" ? null : `${card.source.slug} → `}
        {card.targets.map((t, i) => (
          <Fragment key={i}>
            {i ? ", " : null}
            <Link href={pageHref(t.type, t.slug, t.profile)} className={TEXT_LINK}>
              {newName(card.source, t)}
            </Link>
          </Fragment>
        ))}
      </span>
      <span className="col-span-2 min-w-0 text-fg-muted wrap-anywhere @2xl:col-span-1">{card.reason}</span>
      <time dateTime={card.at} className={cn(ROW_TIME, "col-start-2 row-start-1 @2xl:col-start-auto @2xl:row-start-auto")}>
        {clockTime(card.at)}
      </time>
    </li>
  );
}

/** What is new in the name: the address, or with the same address the kind or the title. */
function newName(source: DreamPageRef, target: DreamPageRef): string {
  if (target.slug !== source.slug) return target.slug;
  return target.type !== source.type ? `${target.type}/${target.slug}` : (target.title ?? target.slug);
}
