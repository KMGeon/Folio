"use client";

import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { Markdown } from "@astryxdesign/core/Markdown";
import { createMarkdownHeadingLinks } from "@astryxdesign/core/Markdown/plugins";
import { Outline, useOutlineFromMarkdown } from "@astryxdesign/core/Outline";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { CopyButton } from "@/components/app/copy-button";
import { notify } from "@/components/app/notify";
import { ErrorState, LoadingState } from "@/components/app/states";
import {
  deleteLibraryDoc,
  libraryCountsKey,
  libraryQueryKey,
  useLibraryDoc,
  useLibraryDocs,
  type LibraryDoc,
  type LibraryKind,
} from "@/lib/api/library";
import { formatDateTime } from "@/lib/format";
import { principlesFrom, readingStatus, sourceBook } from "@/lib/library/books";
import { SHELVES, docPath, editPath, listPath, newPath } from "@/lib/library/shelves";

import { KindBadge, ReadingBadge } from "./kind-badge";

/** One plugin entry shared by Markdown and the outline, so heading ids agree. */
const HEADING_LINKS = [createMarkdownHeadingLinks()];

/** The leading `---` block is for tools; readers do not need it. */
export function stripFrontmatter(md: string): string {
  return md.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, "");
}

/**
 * Reads one doc. `kind` is the shelf the address belongs to; a doc that lives on
 * another shelf (an old link, a doc whose kind was changed) moves to its own address.
 */
export function DocView({ id, kind }: { id: string; kind: LibraryKind }) {
  const doc = useLibraryDoc(id);
  const router = useRouter();
  const elsewhere = doc.data && doc.data.kind !== kind ? docPath(doc.data) : null;
  useEffect(() => {
    if (elsewhere) router.replace(elsewhere);
  }, [elsewhere, router]);

  if (doc.isPending || elsewhere) return <LoadingState />;
  if (doc.isError) return <ErrorState error={doc.error} onRetry={() => void doc.refetch()} />;
  return <DocArticle key={doc.data.id} doc={doc.data} />;
}

function DocArticle({ doc }: { doc: LibraryDoc }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const shelf = SHELVES[doc.kind];
  const all = useLibraryDocs().data ?? [];
  const [fileName, setFileName] = useState(doc.files[0].name);
  const [deleting, setDeleting] = useState(false);
  const file = doc.files.find((f) => f.name === fileName) ?? doc.files[0];
  const body = stripFrontmatter(file.body);
  const outline = useOutlineFromMarkdown(body, { plugins: HEADING_LINKS });
  const taken = doc.kind === "book" ? principlesFrom(doc.id, all) : [];

  const remove = async () => {
    await deleteLibraryDoc(doc.id);
    queryClient.setQueryData<LibraryDoc[]>(libraryQueryKey, (old) => old?.filter((d) => d.id !== doc.id));
    // The list and the menu counts; not this doc's own query, which is about to leave the screen.
    void queryClient.invalidateQueries({ queryKey: libraryQueryKey, exact: true });
    void queryClient.invalidateQueries({ queryKey: libraryCountsKey });
    notify.success(`"${doc.title}" 글을 지웠습니다`);
    router.push(listPath(doc.kind));
  };

  return (
    <>
      <Link
        href={listPath(doc.kind)}
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden />
        {shelf.label}
      </Link>

      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1fr)_220px]">
        <article className="min-w-0">
          <header className="mb-6 flex flex-col gap-3 border-b border-line pb-5">
            <div className="flex items-center gap-2">
              <KindBadge kind={doc.kind} />
              {doc.kind === "book" ? <ReadingBadge status={readingStatus(doc)} /> : null}
            </div>
            <Heading level={1}>{doc.title}</Heading>
            {doc.summary ? <p className="text-fg-muted">{doc.summary}</p> : null}
            {doc.kind === "book" ? <BookFacts doc={doc} /> : null}
            {doc.kind === "principle" ? <Source doc={doc} docs={all} /> : null}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px] text-fg-faint">
              {doc.tags.map((t) => (
                <Link key={t} href={`${shelf.path}?tag=${encodeURIComponent(t)}`} className="hover:text-fg">
                  #{t}
                </Link>
              ))}
              <span className="tabular-nums">{formatDateTime(doc.updated_at)} 수정</span>
              <span className="ml-auto flex flex-wrap items-center gap-2">
                <CopyButton text={file.body} label="원문 복사" />
                <Button
                  size="sm"
                  label="수정"
                  icon={<Pencil aria-hidden />}
                  onClick={() => router.push(editPath(doc))}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  label="삭제"
                  icon={<Trash2 aria-hidden />}
                  onClick={() => setDeleting(true)}
                />
              </span>
            </div>
            {doc.files.length > 1 ? (
              <TabList value={file.name} onChange={setFileName} size="sm" hasDivider aria-label="문서">
                {doc.files.map((f) => (
                  <Tab key={f.name} value={f.name} label={f.name} />
                ))}
              </TabList>
            ) : null}
          </header>

          {body.trim() ? (
            <Markdown plugins={HEADING_LINKS} contentWidth={760} autolink="gfm">
              {body}
            </Markdown>
          ) : (
            <p className="text-fg-muted">이 문서는 비어 있습니다.</p>
          )}
        </article>

        {/* A book's principles show on every width (below the notes on a narrow screen);
            the outline and the related docs only beside a wide one. */}
        <aside className={doc.kind === "book" ? "min-w-0" : "hidden lg:block"}>
          <div className="flex flex-col gap-6 lg:sticky lg:top-20">
            {doc.kind === "book" ? <TakenPrinciples book={doc} principles={taken} /> : null}
            <div className="hidden flex-col gap-6 lg:flex">
              {outline.length ? <Outline items={outline} label="이 글의 목차" density="compact" /> : null}
              <Related doc={doc} docs={all} />
            </div>
          </div>
        </aside>
      </div>

      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title="이 글을 지울까요?"
        description={
          <>
            &ldquo;{doc.title}&rdquo; 글과 안에 든 문서 {doc.files.length}개가 모두 지워집니다. 되돌릴 수 없습니다.
            {taken.length ? ` 이 책을 출처로 둔 원칙 ${taken.length}개는 그대로 남고 출처만 비워집니다.` : null}
          </>
        }
        confirmLabel="삭제"
        onConfirm={remove}
      />
    </>
  );
}

const FACT = "flex items-baseline gap-2";
const FACT_NAME = "text-[13px] text-fg-faint";

/** Who wrote the book and, once it is read, the day it was finished. */
function BookFacts({ doc }: { doc: LibraryDoc }) {
  const finished = readingStatus(doc) === "done" ? doc.finished_on : null;
  if (!doc.author && !finished) return null;
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
      {doc.author ? (
        <div className={FACT}>
          <dt className={FACT_NAME}>지은이</dt>
          <dd>{doc.author}</dd>
        </div>
      ) : null}
      {finished ? (
        <div className={FACT}>
          <dt className={FACT_NAME}>다 읽은 날</dt>
          <dd className="tabular-nums">{finished}</dd>
        </div>
      ) : null}
    </dl>
  );
}

/** Where a principle came from: the book (a link) and the words beside it. */
function Source({ doc, docs }: { doc: LibraryDoc; docs: LibraryDoc[] }) {
  const book = sourceBook(doc, docs);
  if (!book && !doc.source_note) return null;
  return (
    <div role="group" aria-label="출처" className={`${FACT} flex-wrap text-sm`}>
      <span aria-hidden className={FACT_NAME}>
        출처
      </span>
      {book ? (
        <Link href={docPath(book)} className="text-fg underline-offset-2 hover:underline">
          {book.title}
        </Link>
      ) : null}
      {doc.source_note ? <span className="text-fg-muted">{doc.source_note}</span> : null}
    </div>
  );
}

const RAIL_LABEL = "mb-2 text-[12px] text-fg-faint";

/** The principles that name this book, and the way to add one that already names it. */
function TakenPrinciples({ book, principles }: { book: LibraryDoc; principles: LibraryDoc[] }) {
  return (
    <nav aria-label="이 책에서 얻은 원칙" className="border-t border-line pt-4 text-sm lg:border-t-0 lg:pt-0">
      <p className={RAIL_LABEL}>이 책에서 얻은 원칙</p>
      {principles.length ? (
        <ul className="flex flex-col gap-1.5">
          {principles.map((p) => (
            <li key={p.id}>
              <Link href={docPath(p)} className="text-fg-muted hover:text-fg">
                {p.title}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-fg-muted">아직 없습니다</p>
      )}
      <Link
        href={newPath("principle", { source: book.id })}
        className="mt-3 inline-flex items-center gap-1 text-brand hover:underline"
      >
        <Plus className="size-3.5" aria-hidden />
        원칙 추가
      </Link>
    </nav>
  );
}

/** Up to five other docs sharing a tag, most shared tags first. */
function Related({ doc, docs }: { doc: LibraryDoc; docs: LibraryDoc[] }) {
  const mine = new Set(doc.tags.map((t) => t.toLowerCase()));
  const related = docs
    .filter((d) => d.id !== doc.id)
    .map((d) => ({ d, shared: d.tags.filter((t) => mine.has(t.toLowerCase())).length }))
    .filter((x) => x.shared > 0)
    .sort((a, b) => b.shared - a.shared)
    .slice(0, 5);
  if (!related.length) return null;
  return (
    <nav aria-label="같은 태그의 글" className="border-t border-line pt-4 text-sm">
      <p className={RAIL_LABEL}>같은 태그의 글</p>
      <ul className="flex flex-col gap-1.5">
        {related.map(({ d }) => (
          <li key={d.id}>
            <Link href={docPath(d)} className="text-fg-muted hover:text-fg">
              {d.title}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
