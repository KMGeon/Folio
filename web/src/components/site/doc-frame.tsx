"use client";

import { Outline, type OutlineItem } from "@astryxdesign/core/Outline";
import { ArrowLeft, ArrowRight, ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { CopyButton } from "@/components/app/copy-button";
import { CARD_LINK } from "@/components/landing/parts";
import { locateDoc, tabLinks, type DocLink } from "@/lib/site/docs";
import { cn } from "@/lib/utils";

/**
 * What every doc page shares: where it sits, its name, a button that copies it as
 * markdown, the pages before and after, and (from 1280px) the list of its headings.
 */
export function DocFrame({
  href,
  title,
  copyText,
  outline,
  sourceUrl,
  children,
}: {
  href: string;
  title: string;
  copyText: string;
  outline: OutlineItem[];
  /** Where the text can be corrected, for pages written in markdown. */
  sourceUrl?: string;
  children: ReactNode;
}) {
  const here = locateDoc(href);
  return (
    <div className="grid grid-cols-1 gap-12 xl:grid-cols-[minmax(0,1fr)_200px]">
      <article className="min-w-0">
        <header className="mb-8 border-b-2 border-line pb-7">
          {here ? (
            <nav aria-label="현재 위치" className="mb-3 flex items-center gap-1 text-base text-fg-muted">
              <Link href={tabLinks(here.tab)[0].href} className="hover:text-fg">
                {here.tab.label}
              </Link>
              <ChevronRight aria-hidden className="size-3.5" />
              <span className="font-medium text-brand">{here.group.title}</span>
            </nav>
          ) : null}
          <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
            <h1 className="font-pixel text-[30px] leading-[1.3] font-bold text-balance lg:text-[36px]">{title}</h1>
            <div className="-mr-2 pt-1">
              <CopyButton text={copyText} label="페이지 복사" />
            </div>
          </div>
          {here ? <p className="mt-3 text-[15px] leading-7 text-fg-muted">{here.link.description}</p> : null}
        </header>

        {children}

        {here ? (
          <nav aria-label="앞뒤 문서" className="mt-16 grid gap-4 sm:grid-cols-2">
            {here.previous ? <Step link={here.previous} side="previous" /> : <span className="max-sm:hidden" />}
            {here.next ? <Step link={here.next} side="next" /> : null}
          </nav>
        ) : null}
        {sourceUrl ? (
          <p className="mt-6 text-sm text-fg-muted">
            <a href={sourceUrl} className="underline underline-offset-2 hover:text-fg">
              GitHub에서 이 문서 고치기
            </a>
          </p>
        ) : null}
      </article>
      <aside className="hidden xl:block">
        {outline.length > 1 ? (
          <div className="sticky top-[164px] max-h-[calc(100dvh-188px)] overflow-y-auto">
            <p className="mb-3 font-pixel text-[18px] leading-6 font-bold">이 글의 목차</p>
            <Outline items={outline} label="이 글의 목차" density="compact" />
          </div>
        ) : null}
      </aside>
    </div>
  );
}

function Step({ link, side }: { link: DocLink; side: "previous" | "next" }) {
  const next = side === "next";
  const Arrow = next ? ArrowRight : ArrowLeft;
  return (
    <Link
      href={link.href}
      className={cn(
        CARD_LINK,
        "group flex items-center gap-3 p-4",
        next && "flex-row-reverse text-right",
      )}
    >
      <Arrow aria-hidden className="size-4 shrink-0 text-fg-muted group-hover:text-fg" />
      <span className="min-w-0 flex-1">
        <span className="block text-sm text-fg-muted">{next ? "다음" : "이전"}</span>
        <span className="mt-0.5 block text-lg font-bold">{link.label}</span>
      </span>
    </Link>
  );
}
