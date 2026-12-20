"use client";

import { Button } from "@astryxdesign/core/Button";
import { pixel, proportional, Table, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import {
  BookOpen,
  CalendarCheck,
  Clock,
  FileText,
  FolderInput,
  Hash,
  Plus,
  Scale,
  Search,
  Signal,
  Type,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { ColumnLabel, TABLE_LOOK, TableFrame, useRowClick } from "@/components/app/data-table";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import {
  READING_LABELS,
  READING_STATUSES,
  useLibraryDocs,
  type LibraryDoc,
  type LibraryKind,
  type ReadingStatus,
} from "@/lib/api/library";
import { formatDateTime, formatNumber } from "@/lib/format";
import { principlesFrom, readingStatus, sourceBook } from "@/lib/library/books";
import { filterDocs, previewLine, tagCounts } from "@/lib/library/search";
import { SHELVES, docPath, newPath } from "@/lib/library/shelves";
import { cn } from "@/lib/utils";

import { ImportDialog } from "./import-dialog";
import { Highlight, ReadingBadge } from "./kind-badge";

/** One line of a shelf. Every shelf fills the same row; its columns pick what they show. */
type Row = {
  id: string;
  href: string;
  title: string;
  preview: string;
  tags: string[];
  updatedAt: string;
  fileCount: number;
  author: string;
  status: ReadingStatus;
  finishedOn: string | null;
  /** 책: how many principles name it as their source. */
  principles: number;
  /** 원칙: the book it came from, when it still is one. */
  source: { title: string; href: string } | null;
  sourceNote: string;
};

function readStatus(v: string | null): ReadingStatus | "" {
  return (READING_STATUSES as readonly string[]).includes(v ?? "") ? (v as ReadingStatus) : "";
}

/** Search, tag and reading state live in the address so going back from a doc keeps them. */
function useShelfParams() {
  const search = useSearchParams();
  const pathname = usePathname();
  const params = { q: search.get("q") ?? "", tag: search.get("tag") ?? "", status: readStatus(search.get("status")) };
  const update = (next: Partial<typeof params>) => {
    const p = new URLSearchParams(search.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    const qs = p.toString();
    window.history.replaceState(null, "", qs ? `${pathname}?${qs}` : pathname);
  };
  return { params, update };
}

const faint = <span className="text-fg-faint">-</span>;

/** The columns between the title and the tags: what only this kind of doc has. */
function ownColumns(kind: LibraryKind): TableColumn<Row>[] {
  if (kind === "book") {
    return [
      {
        key: "author",
        header: <ColumnLabel icon={UserRound} label="지은이" />,
        width: pixel(180),
        renderCell: (row) => (row.author ? <span className="truncate text-fg-muted">{row.author}</span> : faint),
      },
      {
        key: "status",
        header: <ColumnLabel icon={Signal} label="상태" />,
        width: pixel(104),
        renderCell: (row) => <ReadingBadge status={row.status} />,
      },
      {
        key: "principles",
        header: <ColumnLabel icon={Scale} label="원칙" />,
        width: pixel(80),
        renderCell: (row) =>
          row.principles ? <span className="text-fg-muted tabular-nums">{formatNumber(row.principles)}개</span> : faint,
      },
      {
        key: "finishedOn",
        header: <ColumnLabel icon={CalendarCheck} label="다 읽은 날" />,
        width: pixel(128),
        renderCell: (row) =>
          row.finishedOn ? <span className="text-fg-muted tabular-nums">{row.finishedOn}</span> : faint,
      },
    ];
  }
  if (kind === "principle") {
    return [
      {
        key: "source",
        header: <ColumnLabel icon={BookOpen} label="출처" />,
        width: pixel(280),
        renderCell: (row) =>
          row.source || row.sourceNote ? (
            <span className="flex min-w-0 items-baseline gap-2 text-[13px]">
              {row.source ? (
                <Link href={row.source.href} className="truncate text-fg hover:underline">
                  {row.source.title}
                </Link>
              ) : null}
              {row.sourceNote ? <span className="truncate text-fg-muted">{row.sourceNote}</span> : null}
            </span>
          ) : (
            faint
          ),
      },
    ];
  }
  return [];
}

/**
 * One shelf of the library: every doc of one kind, searched and narrowed inside
 * that kind. Shelves differ only in a few columns (a book's author and reading
 * state, a principle's source) and in the book shelf's reading-state chips.
 */
export function ShelfView({ kind }: { kind: LibraryKind }) {
  const shelf = SHELVES[kind];
  const docs = useLibraryDocs();
  const router = useRouter();
  const { params, update } = useShelfParams();
  const [importing, setImporting] = useState(false);
  const isBooks = kind === "book";

  const all = useMemo(() => docs.data ?? [], [docs.data]);
  const mine = useMemo(() => all.filter((d) => d.kind === kind), [all, kind]);
  const status = isBooks ? params.status : "";
  const shown = useMemo(
    () => filterDocs(mine, { q: params.q, kind: "", tag: params.tag, status }),
    [mine, params.q, params.tag, status],
  );
  const tags = useMemo(() => tagCounts(mine), [mine]);
  const rowClick = useRowClick<Row>((row) => router.push(row.href));

  const rows: Row[] = shown.map((d: LibraryDoc) => {
    const book = kind === "principle" ? sourceBook(d, all) : null;
    return {
      id: d.id,
      href: docPath(d),
      title: d.title,
      preview: previewLine(d, params.q),
      tags: d.tags,
      updatedAt: d.updated_at,
      fileCount: d.files.length,
      author: d.author ?? "",
      status: readingStatus(d),
      finishedOn: d.finished_on ?? null,
      principles: isBooks ? principlesFrom(d.id, all).length : 0,
      source: book ? { title: book.title, href: docPath(book) } : null,
      sourceNote: d.source_note ?? "",
    };
  });

  const columns: TableColumn<Row>[] = [
    {
      key: "title",
      header: <ColumnLabel icon={Type} label={kind === "principle" ? "원칙" : "제목"} />,
      width: proportional(1, { minWidth: 320 }),
      renderCell: (row) => (
        <div className="flex min-w-0 flex-col py-0.5">
          <Link href={row.href} className="truncate font-medium text-fg hover:underline">
            <Highlight text={row.title} q={params.q} />
          </Link>
          {row.preview ? (
            <span className="truncate text-[13px] text-fg-muted">
              <Highlight text={row.preview} q={params.q} />
            </span>
          ) : null}
        </div>
      ),
    },
    ...ownColumns(kind),
    {
      key: "tags",
      header: <ColumnLabel icon={Hash} label="태그" />,
      width: pixel(220),
      renderCell: (row) => (
        <span className="flex flex-wrap gap-x-2 text-[13px] text-fg-muted">
          {row.tags.map((t) => (
            <span key={t}>#{t}</span>
          ))}
        </span>
      ),
    },
    ...(shelf.room === "docs"
      ? [
          {
            key: "fileCount",
            header: <ColumnLabel icon={FileText} label="문서" />,
            width: pixel(80),
            renderCell: (row: Row) => <span className="text-fg-muted tabular-nums">{row.fileCount}개</span>,
          } satisfies TableColumn<Row>,
        ]
      : []),
    {
      key: "updatedAt",
      header: <ColumnLabel icon={Clock} label="수정" />,
      width: pixel(150),
      renderCell: (row) => (
        <span className="whitespace-nowrap text-fg-muted tabular-nums">{formatDateTime(row.updatedAt)}</span>
      ),
    },
  ];

  const statusCount = (s: ReadingStatus | "") => (s ? mine.filter((d) => readingStatus(d) === s).length : mine.length);

  return (
    <>
      <PageHeader
        title={shelf.label}
        description={shelf.description}
        actions={
          <>
            {kind === "skill" ? (
              <Button label="폴더 가져오기" icon={<FolderInput aria-hidden />} onClick={() => setImporting(true)} />
            ) : null}
            <Button
              label={shelf.newLabel}
              variant="primary"
              icon={<Plus aria-hidden />}
              onClick={() => router.push(newPath(kind))}
            />
          </>
        }
      />

      <div className="mb-3">
        <TextInput
          type="search"
          label="제목과 본문에서 찾기"
          isLabelHidden
          width="100%"
          startIcon={Search}
          value={params.q}
          placeholder={`${shelf.label} 안에서 제목, 요약, 태그, 본문으로 찾기`}
          onChange={(v) => update({ q: v })}
        />
      </div>

      {isBooks || tags.length ? (
        <div className="mb-4 flex flex-wrap items-center gap-1.5">
          {isBooks ? (
            <div role="group" aria-label="읽기 상태로 거르기" className="flex flex-wrap gap-1.5">
              {(["", ...READING_STATUSES] as const).map((s) => (
                <Chip
                  key={s || "all"}
                  label={s ? READING_LABELS[s] : "전체"}
                  count={statusCount(s)}
                  active={params.status === s}
                  onClick={() => update({ status: params.status === s ? "" : s })}
                />
              ))}
            </div>
          ) : null}
          {isBooks && tags.length ? <span aria-hidden className="mx-1.5 h-4 w-px bg-line-strong" /> : null}
          {tags.length ? (
            <div role="group" aria-label="태그로 거르기" className="flex flex-wrap gap-1">
              {tags.map(({ tag, count }) => {
                const active = params.tag.toLowerCase() === tag.toLowerCase();
                return (
                  <button
                    key={tag}
                    type="button"
                    aria-pressed={active}
                    onClick={() => update({ tag: active ? "" : tag })}
                    className={cn(
                      "rounded px-1.5 py-0.5 text-[13px] outline-none focus-visible:ring-2 focus-visible:ring-brand",
                      active ? "bg-brand-muted text-brand" : "text-fg-muted hover:text-fg",
                    )}
                  >
                    #{tag} <span className="text-fg-faint tabular-nums">{count}</span>
                  </button>
                );
              })}
            </div>
          ) : null}
        </div>
      ) : null}

      {docs.isPending ? (
        <LoadingState />
      ) : docs.isError ? (
        <ErrorState error={docs.error} onRetry={() => void docs.refetch()} />
      ) : mine.length === 0 ? (
        <EmptyState title={shelf.emptyTitle} description={shelf.emptyHint} />
      ) : rows.length === 0 ? (
        <EmptyState title="찾는 글이 없습니다" description="검색어나 거르기를 바꿔 보세요." />
      ) : (
        <TableFrame>
          <Table
            data={rows}
            columns={columns}
            idKey="id"
            aria-label={`${shelf.label} 목록`}
            plugins={{ rowClick }}
            {...TABLE_LOOK}
          />
        </TableFrame>
      )}

      {kind === "skill" ? <ImportDialog open={importing} onOpenChange={setImporting} /> : null}
    </>
  );
}

function Chip({
  label,
  count,
  active,
  onClick,
}: {
  label: string;
  count: number;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      aria-label={`${label} ${formatNumber(count)}개`}
      onClick={onClick}
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border px-3 text-[13px] whitespace-nowrap outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand",
        active
          ? "border-line-strong bg-raised text-fg"
          : "border-line text-fg-muted hover:border-line-strong hover:text-fg",
      )}
    >
      {label}
      <span className="text-fg-faint tabular-nums">{formatNumber(count)}</span>
    </button>
  );
}
