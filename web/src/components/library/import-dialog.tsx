"use client";

import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { useQueryClient } from "@tanstack/react-query";
import { FolderOpen } from "lucide-react";
import { useRef, useState, type ChangeEvent } from "react";

import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { createLibraryDoc, libraryQueryKey } from "@/lib/api/library";
import { draftsFromFolder, type ImportDraft } from "@/lib/library/folder-import";

import { KindBadge } from "./kind-badge";

const TEXT_FILE = /\.(md|mdx|markdown|txt)$/i;
const MAX_FILE_BYTES = 512 * 1024;

type Status = { state: "idle" } | { state: "saving" } | { state: "done" } | { state: "failed"; reason: string };

/**
 * Picks a folder (for example ~/.claude/skills), shows what would become docs,
 * and saves the chosen ones one by one. The server refuses any doc with a
 * secret in it; that doc is reported and the rest still go in.
 */
export function ImportDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [drafts, setDrafts] = useState<ImportDraft[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [status, setStatus] = useState<Record<string, Status>>({});
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setDrafts([]);
    setChosen(new Set());
    setStatus({});
  };

  const close = (next: boolean) => {
    if (busy) return;
    if (!next) reset();
    onOpenChange(next);
  };

  const pick = async (e: ChangeEvent<HTMLInputElement>) => {
    const list = [...(e.target.files ?? [])].filter((f) => TEXT_FILE.test(f.name) && f.size <= MAX_FILE_BYTES);
    e.target.value = "";
    const files = await Promise.all(list.map(async (f) => ({ path: f.webkitRelativePath || f.name, text: await f.text() })));
    const next = draftsFromFolder(files);
    setDrafts(next);
    setChosen(new Set(next.map((d) => d.source)));
    setStatus({});
    if (!next.length) notify.error("가져올 .md 문서를 찾지 못했습니다");
  };

  const toggle = (source: string) =>
    setChosen((s) => {
      const n = new Set(s);
      if (n.has(source)) n.delete(source);
      else n.add(source);
      return n;
    });

  const save = async () => {
    setBusy(true);
    let ok = 0;
    for (const d of drafts) {
      if (!chosen.has(d.source) || status[d.source]?.state === "done") continue;
      setStatus((s) => ({ ...s, [d.source]: { state: "saving" } }));
      try {
        await createLibraryDoc(d.doc);
        ok += 1;
        setStatus((s) => ({ ...s, [d.source]: { state: "done" } }));
      } catch (err) {
        setStatus((s) => ({ ...s, [d.source]: { state: "failed", reason: errorMessage(err) } }));
      }
    }
    setBusy(false);
    await queryClient.invalidateQueries({ queryKey: libraryQueryKey });
    if (ok) notify.success(`${ok}개를 자료에 담았습니다`);
  };

  const pending = drafts.filter((d) => chosen.has(d.source) && status[d.source]?.state !== "done").length;
  const failed = drafts.filter((d) => status[d.source]?.state === "failed").length;

  return (
    <Dialog isOpen={open} onOpenChange={close} purpose={busy ? "required" : "form"} width={720}>
      <Layout
        header={
          <DialogHeader
            title="폴더 가져오기"
            subtitle="하위 폴더 하나가 스킬 하나가 되고, 바로 안의 .md 파일은 메모 하나가 됩니다. 비밀값이 든 글은 저장하지 않습니다."
          />
        }
        content={
          <LayoutContent>
            <input
              ref={inputRef}
              type="file"
              className="hidden"
              // Directory picking is non-standard but works in every current desktop browser.
              {...{ webkitdirectory: "", directory: "" }}
              multiple
              onChange={(e) => void pick(e)}
            />
            {drafts.length === 0 ? (
              <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-line px-6 py-10 text-center">
                <p className="text-sm text-fg-muted">
                  예: <code className="font-mono">~/.claude/skills</code>, <code className="font-mono">~/.claude/commands</code>
                </p>
                <p className="text-[13px] text-fg-faint">
                  Finder에서 숨김 폴더가 안 보이면 ⌘ + Shift + . 을 누르세요.
                </p>
                <Button label="폴더 고르기" variant="primary" icon={<FolderOpen aria-hidden />} onClick={() => inputRef.current?.click()} />
              </div>
            ) : (
              <ul className="flex max-h-[420px] flex-col divide-y divide-line overflow-y-auto rounded-lg border border-line">
                {drafts.map((d) => {
                  const st = status[d.source] ?? { state: "idle" };
                  return (
                    <li key={d.source} className="flex items-start gap-3 px-4 py-2.5">
                      <input
                        type="checkbox"
                        className="mt-1"
                        aria-label={`${d.doc.title} 담기`}
                        checked={chosen.has(d.source)}
                        disabled={busy || st.state === "done"}
                        onChange={() => toggle(d.source)}
                      />
                      <div className="flex min-w-0 flex-1 flex-col">
                        <span className="flex items-center gap-2">
                          <KindBadge kind={d.doc.kind} />
                          <span className="truncate font-medium text-fg">{d.doc.title}</span>
                          <span className="text-[12px] text-fg-faint">문서 {d.doc.files.length}개</span>
                        </span>
                        <span className="truncate font-mono text-[12px] text-fg-faint">{d.source}</span>
                        {st.state === "failed" ? <span className="text-[13px] text-danger">{st.reason}</span> : null}
                      </div>
                      <span className="shrink-0 text-[12px] text-fg-muted">
                        {st.state === "saving" ? "담는 중" : st.state === "done" ? "담음 ✓" : st.state === "failed" ? "건너뜀" : null}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <div className="flex w-full flex-wrap items-center justify-between gap-2">
              <span className="text-[13px] text-fg-muted">
                {drafts.length ? `${drafts.length}개 중 ${chosen.size}개 고름${failed ? ` · ${failed}개 건너뜀` : ""}` : null}
              </span>
              <span className="flex gap-2">
                {drafts.length ? <Button label="다른 폴더" isDisabled={busy} onClick={() => inputRef.current?.click()} /> : null}
                <Button label="닫기" isDisabled={busy} onClick={() => close(false)} />
                {drafts.length ? (
                  <Button
                    variant="primary"
                    label={busy ? "담는 중입니다" : `${pending}개 담기`}
                    isDisabled={busy || pending === 0}
                    onClick={() => void save()}
                  />
                ) : null}
              </span>
            </div>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
