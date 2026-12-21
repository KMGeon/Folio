"use client";

import { Button } from "@astryxdesign/core/Button";
import { pixel, proportional, Table, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Clock, FileText, FolderInput, Hash, Plus, Search, Type } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { ColumnLabel, TABLE_LOOK, TableFrame, useRowClick } from "@/components/app/data-table";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { useLibraryDocs, type LibraryDoc, type LibraryKind } from "@/lib/api/library";
import { formatDateTime } from "@/lib/format";
import { filterDocs, previewLine, tagCounts } from "@/lib/library/search";
import { SHELVES, docPath, newPath } from "@/lib/library/shelves";
import { cn } from "@/lib/utils";

import { ImportDialog } from "./import-dialog";
import { Highlight } from "./kind-badge";

/** One line of a shelf. */
type Row = {
  id: string;
  href: string;
  title: string;
  preview: string;
  tags: string[];
  updatedAt: string;
  fileCount: number;
};

/** Search and tag live in the address so going back from a doc keeps them. */
function useShelfParams() {
  const search = useSearchParams();
  const pathname = usePathname();
  const params = { q: search.get("q") ?? "", tag: search.get("tag") ?? "" };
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

/**
 * One shelf of the library: every doc of one kind, searched and narrowed inside
 * that kind.
 */
export function ShelfView({ kind }: { kind: LibraryKind }) {
  const shelf = SHELVES[kind];
  const docs = useLibraryDocs();
  const router = useRouter();
  const { params, update } = useShelfParams();
  const [importing, setImporting] = useState(false);

  const mine = useMemo(() => (docs.data ?? []).filter((d) => d.kind === kind), [docs.data, kind]);
  const shown = useMemo(
    () => filterDocs(mine, { q: params.q, kind: "", tag: params.tag }),
    [mine, params.q, params.tag],
  );
  const tags = useMemo(() => tagCounts(mine), [mine]);
  const rowClick = useRowClick<Row>((row) => router.push(row.href));

  const rows: Row[] = shown.map((d: LibraryDoc) => ({
    id: d.id,
    href: docPath(d),
    title: d.title,
    preview: previewLine(d, params.q),
    tags: d.tags,
    updatedAt: d.updated_at,
    fileCount: d.files.length,
  }));

  const columns: TableColumn<Row>[] = [
    {
      key: "title",
      header: <ColumnLabel icon={Type} label="제목" />,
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
    {
      key: "fileCount",
      header: <ColumnLabel icon={FileText} label="문서" />,
      width: pixel(80),
      renderCell: (row) => <span className="text-fg-muted tabular-nums">{row.fileCount}개</span>,
    },
    {
      key: "updatedAt",
      header: <ColumnLabel icon={Clock} label="수정" />,
      width: pixel(150),
      renderCell: (row) => (
        <span className="whitespace-nowrap text-fg-muted tabular-nums">{formatDateTime(row.updatedAt)}</span>
      ),
    },
  ];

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

      {tags.length ? (
        <div role="group" aria-label="태그로 거르기" className="mb-4 flex flex-wrap gap-1">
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
