"use client";

import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { Markdown } from "@astryxdesign/core/Markdown";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Selector } from "@astryxdesign/core/Selector";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FilePlus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";

import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import {
  KIND_LABELS,
  READING_LABELS,
  READING_STATUSES,
  createLibraryDoc,
  libraryDocKey,
  libraryQueryKey,
  updateLibraryDoc,
  useLibraryDoc,
  useLibraryDocs,
  type LibraryDoc,
  type LibraryDocInput,
  type LibraryFile,
  type LibraryKind,
  type ReadingStatus,
} from "@/lib/api/library";
import { readingStatus } from "@/lib/library/books";
import { readFrontmatter } from "@/lib/library/frontmatter";
import { ROOMS, SHELVES, docPath, editPath, listPath } from "@/lib/library/shelves";

import { stripFrontmatter } from "./doc-view";

const TEXT_FILE = /\.(md|mdx|markdown|txt)$/i;

function emptyDoc(kind: LibraryKind): LibraryDocInput {
  return { title: "", kind, summary: "", tags: [], files: [{ name: "본문", body: "" }] };
}

export function parseTags(text: string): string[] {
  return text
    .split(/[,\n]/)
    .map((t) => t.trim().replace(/^#/, ""))
    .filter(Boolean);
}

/** A name not yet taken: `name`, `name (2)`, `name (3)` … */
export function freeName(name: string, taken: string[]): string {
  if (!taken.includes(name)) return name;
  for (let i = 2; ; i += 1) {
    const next = `${name} (${i})`;
    if (!taken.includes(next)) return next;
  }
}

/** Edits a saved doc. `kind` is the shelf of the address; a doc of another shelf moves to its own. */
export function EditDoc({ id, kind }: { id: string; kind: LibraryKind }) {
  const doc = useLibraryDoc(id);
  // Once the doc is here, a failed background refresh does not take the open editor away.
  if (!doc.data) {
    return doc.isError ? <ErrorState error={doc.error} onRetry={() => void doc.refetch()} /> : <LoadingState />;
  }
  return <OpenEditor key={doc.data.id} doc={doc.data} kind={kind} />;
}

/**
 * The doc as it was when the editor opened decides where the editor belongs. A save that
 * changes the kind puts the new kind in the cache under the open editor; that must not move
 * the editor, because the save itself goes on to the doc's place on its new shelf.
 */
function OpenEditor({ doc, kind }: { doc: LibraryDoc; kind: LibraryKind }) {
  const [opened] = useState(doc);
  const router = useRouter();
  const elsewhere = opened.kind !== kind ? editPath(opened) : null;
  useEffect(() => {
    if (elsewhere) router.replace(elsewhere);
  }, [elsewhere, router]);

  if (elsewhere) return <LoadingState />;
  return <DocEditor kind={opened.kind} initial={opened} />;
}

/**
 * Writes a new doc for the shelf `kind`, or changes `initial`. A skill, a guide and
 * a note may turn into one another; a book and a principle stay what they are and
 * carry their own fields (author and reading state; the book a principle came from).
 */
export function DocEditor({ kind: shelfKind, initial }: { kind: LibraryKind; initial?: LibraryDoc }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const search = useSearchParams();
  const start = initial ?? emptyDoc(shelfKind);
  const [title, setTitle] = useState(start.title);
  const [kind, setKind] = useState<LibraryKind>(start.kind);
  const [summary, setSummary] = useState(start.summary);
  const [tagText, setTagText] = useState(start.tags.join(", "));
  const [files, setFiles] = useState<LibraryFile[]>(start.files);
  const [current, setCurrent] = useState(0);
  const [author, setAuthor] = useState(start.author ?? "");
  const [status, setStatus] = useState<ReadingStatus>(initial ? readingStatus(initial) : "todo");
  const [finishedOn, setFinishedOn] = useState<string | null>(start.finished_on ?? null);
  // A new principle may arrive from a book's "원칙 추가" link, which names the book in the address.
  const [sourceId, setSourceId] = useState<string | null>(initial ? (initial.source_id ?? null) : search.get("source"));
  const [sourceNote, setSourceNote] = useState(start.source_note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const submitting = useRef(false);

  const shelf = SHELVES[kind];
  const books = useBooks(kind === "principle");
  // Only a book that is really on the shelf counts. While the books are not known (loading, or
  // the list could not be read) the source stays as it was, and the server checks it on save.
  const source = books.list ? (books.list.find((b) => b.id === sourceId)?.id ?? null) : sourceId;

  const file = files[Math.min(current, files.length - 1)];
  const setFile = (patch: Partial<LibraryFile>) =>
    setFiles((fs) => fs.map((f, i) => (i === current ? { ...f, ...patch } : f)));

  const addFile = (name = "새 문서.md", body = "") => {
    setFiles((fs) => [...fs, { name: freeName(name, fs.map((f) => f.name)), body }]);
    setCurrent(files.length);
  };

  const removeFile = () => {
    if (files.length < 2) return;
    setFiles((fs) => fs.filter((_, i) => i !== current));
    setCurrent((c) => Math.max(0, c - 1));
  };

  /** Dropped text files become documents; the first one fills an empty draft. */
  const onDrop = async (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const dropped = [...e.dataTransfer.files].filter((f) => TEXT_FILE.test(f.name));
    if (!dropped.length) {
      notify.error(".md, .txt 파일만 넣을 수 있습니다");
      return;
    }
    const read = await Promise.all(dropped.map(async (f) => ({ name: f.name, body: await f.text() })));
    const blank = files.length === 1 && !files[0].body.trim();
    setFiles((fs) => {
      const base = blank ? [] : fs;
      const names = base.map((f) => f.name);
      const added = read.map((r) => {
        const name = freeName(r.name, names);
        names.push(name);
        return { name, body: r.body };
      });
      return [...base, ...added];
    });
    setCurrent(blank ? 0 : files.length);
    const fm = readFrontmatter(read[0].body);
    if (!title.trim()) setTitle(fm.name ?? read[0].name.replace(TEXT_FILE, ""));
    if (!summary.trim() && fm.description) setSummary(fm.description.slice(0, 300));
    if (blank && shelf.room === "docs" && /^skill\.md$/i.test(read[0].name)) setKind("skill");
  };

  const names = files.map((f) => f.name.trim());
  const nameProblem = names.some((n) => !n)
    ? "문서 이름을 비울 수 없습니다"
    : new Set(names).size !== names.length
      ? "문서 이름이 겹칩니다"
      : null;
  const canSave = title.trim().length > 0 && !nameProblem && !busy;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSave || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(null);
    const body: LibraryDocInput = {
      title: title.trim(),
      kind,
      summary: summary.trim(),
      tags: parseTags(tagText),
      files: files.map((f) => ({ name: f.name.trim(), body: f.body })),
      ...(kind === "book"
        ? { author: author.trim(), reading_status: status, finished_on: status === "done" ? finishedOn : null }
        : {}),
      ...(kind === "principle" ? { source_id: source, source_note: sourceNote.trim() } : {}),
    };
    try {
      const saved = initial ? await updateLibraryDoc(initial.id, body) : await createLibraryDoc(body);
      queryClient.setQueryData(libraryDocKey(saved.id), saved);
      void queryClient.invalidateQueries({ queryKey: libraryQueryKey });
      notify.success(initial ? "고친 내용을 저장했습니다" : SHELVES[saved.kind].saved);
      router.push(docPath(saved));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  };

  const back = initial ? docPath(initial) : listPath(shelfKind);

  return (
    <form onSubmit={(e) => void save(e)}>
      <Link href={back} className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg">
        <ArrowLeft className="size-4" aria-hidden />
        {initial ? "글로 돌아가기" : SHELVES[shelfKind].label}
      </Link>
      <PageHeader
        title={initial ? `${shelf.label} 고치기` : shelf.newLabel}
        description="마크다운으로 쓰면 오른쪽에 읽기 화면 그대로 보입니다. .md 파일을 끌어다 놓아도 됩니다."
        actions={
          <>
            <Button label="취소" isDisabled={busy} onClick={() => router.push(back)} />
            <Button type="submit" variant="primary" label={busy ? "저장하는 중입니다" : "저장"} isDisabled={!canSave} />
          </>
        }
      />

      {error ? (
        <p role="alert" className="mb-4 rounded-lg border border-danger bg-danger-muted px-4 py-3 text-sm text-danger">
          {error}
        </p>
      ) : null}

      <div
        className={`mb-4 grid grid-cols-1 gap-3 ${
          shelf.room === "docs" ? "md:grid-cols-[minmax(0,2fr)_160px_minmax(0,2fr)]" : "md:grid-cols-2"
        }`}
      >
        <TextInput label="제목" value={title} onChange={setTitle} isDisabled={busy} autoComplete="off" />
        {shelf.room === "docs" ? (
          <Selector
            label="종류"
            width="100%"
            value={kind}
            isDisabled={busy}
            onChange={(v) => setKind(v as LibraryKind)}
            options={ROOMS.docs.kinds.map((k) => ({ value: k, label: KIND_LABELS[k] }))}
          />
        ) : null}
        <TextInput
          label="태그 (쉼표로 구분)"
          value={tagText}
          onChange={setTagText}
          isDisabled={busy}
          placeholder="리뷰, git"
          autoComplete="off"
        />
      </div>

      {kind === "book" ? (
        <div className="mb-4 grid grid-cols-1 items-end gap-3 md:grid-cols-[minmax(0,1fr)_auto_220px]">
          <TextInput label="지은이" value={author} onChange={setAuthor} isDisabled={busy} autoComplete="off" />
          <div className="flex flex-col gap-1.5">
            <span aria-hidden className="text-sm font-medium">
              읽기 상태
            </span>
            <SegmentedControl label="읽기 상태" value={status} onChange={(v) => setStatus(v as ReadingStatus)}>
              {READING_STATUSES.map((s) => (
                <SegmentedControlItem key={s} value={s} label={READING_LABELS[s]} />
              ))}
            </SegmentedControl>
          </div>
          {status === "done" ? (
            <DateInput
              label="다 읽은 날"
              value={(finishedOn ?? undefined) as ISODateString | undefined}
              onChange={(v) => setFinishedOn(v ?? null)}
              isDisabled={busy}
            />
          ) : null}
        </div>
      ) : null}

      {kind === "principle" ? (
        <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          <Selector
            label="출처 책"
            width="100%"
            hasClear
            hasSearch
            placeholder="책에서 얻은 것이 아니면 비워 둡니다"
            value={source}
            isDisabled={busy}
            onChange={setSourceId}
            options={(books.list ?? []).map((b) => ({ value: b.id, label: b.title }))}
            description={books.failed ? "책 목록을 불러오지 못했습니다. 저장해도 출처는 그대로 둡니다" : undefined}
          />
          <TextInput
            label="출처 메모"
            value={sourceNote}
            onChange={(v) => setSourceNote(v.slice(0, 200))}
            isDisabled={busy}
            placeholder="몇 장인지, 책이 아니면 어디서 얻었는지"
            autoComplete="off"
          />
        </div>
      ) : null}

      <div className="mb-5">
        <TextInput
          label="한 줄 요약 (선택)"
          value={summary}
          onChange={(v) => setSummary(v.slice(0, 300))}
          isDisabled={busy}
          description={`${summary.length}/300자 · 목록에서 제목 아래 보입니다`}
          autoComplete="off"
        />
      </div>

      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <TabList value={String(current)} onChange={(v) => setCurrent(Number(v))} size="sm" aria-label="문서">
          {files.map((f, i) => (
            <Tab key={i} value={String(i)} label={f.name || "(이름 없음)"} />
          ))}
        </TabList>
        <div className="flex gap-2">
          <Button size="sm" label="문서 추가" icon={<FilePlus aria-hidden />} isDisabled={busy} onClick={() => addFile()} />
          <Button
            size="sm"
            variant="ghost"
            label="이 문서 빼기"
            icon={<Trash2 aria-hidden />}
            isDisabled={busy || files.length < 2}
            onClick={removeFile}
          />
        </div>
      </div>

      <div
        className={`grid grid-cols-1 gap-4 rounded-lg lg:grid-cols-2 ${dragging ? "ring-2 ring-brand" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => void onDrop(e)}
      >
        <div className="flex min-w-0 flex-col gap-3">
          <TextInput
            label="문서 이름"
            size="sm"
            value={file.name}
            onChange={(v) => setFile({ name: v })}
            isDisabled={busy}
            status={nameProblem ? { type: "error", message: nameProblem } : undefined}
            autoComplete="off"
          />
          <div className="[&_textarea]:font-mono [&_textarea]:text-[13px]">
            <TextArea
              label="본문 (마크다운)"
              value={file.body}
              onChange={(v) => setFile({ body: v })}
              isDisabled={busy}
              rows={24}
              placeholder={shelf.bodyHint}
            />
          </div>
        </div>
        <section aria-label="미리보기" className="min-w-0 rounded-lg border border-line bg-surface px-6 py-5">
          <p className="mb-3 text-[12px] text-fg-faint">미리보기</p>
          {stripFrontmatter(file.body).trim() ? (
            <Markdown contentWidth="100%">{stripFrontmatter(file.body)}</Markdown>
          ) : (
            <p className="text-sm text-fg-faint">본문을 쓰면 여기에 보입니다.</p>
          )}
        </section>
      </div>
    </form>
  );
}

/**
 * The books a principle can name as its source; `list` is null while they are not known.
 * The shelf is read only when a principle is being written.
 */
function useBooks(wanted: boolean): { list: LibraryDoc[] | null; failed: boolean } {
  const docs = useLibraryDocs(wanted);
  if (!wanted || !docs.data) return { list: null, failed: wanted && docs.isError };
  return { list: docs.data.filter((d) => d.kind === "book"), failed: false };
}
