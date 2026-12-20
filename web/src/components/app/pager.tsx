"use client";

import { IconButton } from "@astryxdesign/core/IconButton";
import { Selector } from "@astryxdesign/core/Selector";
import { TextInput } from "@astryxdesign/core/TextInput";
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";
import { useState } from "react";

import { formatNumber } from "@/lib/format";

export const PAGE_SIZES: readonly number[] = [20, 50, 100];

/** "N개 중 a–b", page size, first / previous / page number / next / last. Pages count from 1. */
export function Pager({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
  pageSizes = PAGE_SIZES,
  jump: withJump = false,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  /** Leave out to hide the page size choice. */
  onPageSize?: (size: number) => void;
  pageSizes?: readonly number[];
  /** Adds a box to type a page number. */
  jump?: boolean;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const [jumpText, setJump] = useState(String(page));
  const [seenPage, setSeenPage] = useState(page);
  if (seenPage !== page) {
    setSeenPage(page);
    setJump(String(page));
  }
  if (total === 0) return null;

  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const go = (p: number) => {
    const next = Math.max(1, Math.min(pages, p));
    if (next !== page) onPage(next);
    else setJump(String(page));
  };
  const submitJump = () => {
    const n = Number(jumpText);
    if (Number.isFinite(n) && n >= 1) go(Math.floor(n));
    else setJump(String(page));
  };

  return (
    <nav
      aria-label="쪽 이동"
      className="flex flex-wrap items-center justify-between gap-3 pt-4 text-[13px] text-fg-muted"
    >
      <span className="tabular-nums">
        {formatNumber(total)}개 중 {formatNumber(from)}–{formatNumber(to)}
      </span>
      <div className="flex items-center gap-1.5">
        {onPageSize ? (
          <Selector
            label="한 쪽에 보일 개수"
            isLabelHidden
            size="sm"
            value={String(pageSize)}
            options={pageSizes.map((n) => ({ value: String(n), label: `${n}개씩` }))}
            onChange={(v) => onPageSize(Number(v))}
            containerClassName="mr-1"
          />
        ) : null}
        <IconButton
          label="처음 쪽"
          icon={<ChevronsLeft aria-hidden />}
          size="sm"
          variant="ghost"
          isDisabled={page <= 1}
          onClick={() => go(1)}
        />
        <IconButton
          label="이전 쪽"
          icon={<ChevronLeft aria-hidden />}
          size="sm"
          variant="ghost"
          isDisabled={page <= 1}
          onClick={() => go(page - 1)}
        />
        {withJump ? (
          <form
            className="flex items-center gap-1.5 whitespace-nowrap tabular-nums"
            onSubmit={(e) => {
              e.preventDefault();
              submitJump();
            }}
            onBlur={submitJump}
          >
            <TextInput
              label="쪽 번호"
              isLabelHidden
              size="sm"
              width={56}
              value={jumpText}
              inputMode="numeric"
              onChange={(value) => setJump(value)}
            />
            <span>/ {formatNumber(pages)}</span>
          </form>
        ) : (
          <span className="px-1 tabular-nums">
            {formatNumber(page)} / {formatNumber(pages)}
          </span>
        )}
        <IconButton
          label="다음 쪽"
          icon={<ChevronRight aria-hidden />}
          size="sm"
          variant="ghost"
          isDisabled={page >= pages}
          onClick={() => go(page + 1)}
        />
        <IconButton
          label="끝 쪽"
          icon={<ChevronsRight aria-hidden />}
          size="sm"
          variant="ghost"
          isDisabled={page >= pages}
          onClick={() => go(pages)}
        />
      </div>
    </nav>
  );
}
