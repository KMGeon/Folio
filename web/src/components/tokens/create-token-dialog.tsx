"use client";

import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { CodeBlock } from "@/components/app/code-block";
import { CopyButton } from "@/components/app/copy-button";
import { errorMessage } from "@/components/app/states";
import { createToken, tokensQueryKey } from "@/lib/api/tokens";
import { useMe } from "@/lib/api/me";
import { memoryBaseUrl } from "@/lib/api-docs";
import { permits } from "@/lib/rbac";
import { useSiteOrigin } from "@/lib/site-origin";

import { JOB_REPORT_SCOPES, MEMORY_SCOPES } from "./token-scopes";

export const TOKEN_NAME_MAX = 60;

/**
 * Makes a token and shows its raw text once. The raw text lives only in this
 * component's state: it is cleared on close and never goes to the query cache,
 * storage, the address bar or the console.
 */
export function CreateTokenDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const queryClient = useQueryClient();
  const origin = useSiteOrigin();
  const rawRef = useRef<HTMLDivElement>(null);
  // A second submit in the same tick would run before `busy` renders.
  const submitting = useRef(false);
  const [name, setName] = useState("");
  const [agent, setAgent] = useState("");
  // A token for scheduled jobs only reports their runs. Only admins see the box; the server checks too.
  const [jobReport, setJobReport] = useState(false);
  const isAdmin = permits(useMe()?.role, "system:manage");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [raw, setRaw] = useState<string | null>(null);

  const trimmed = name.trim();
  const nameValid = trimmed.length >= 1 && trimmed.length <= TOKEN_NAME_MAX;

  // Whatever closes the dialog (the parent included), the raw token must not stay in memory.
  // Done while rendering instead of in an effect so no frame shows it after close.
  if (!open && raw !== null) setRaw(null);

  const handleOpenChange = (next: boolean) => {
    if (busy) return;
    if (!next) {
      setName("");
      setAgent("");
      setJobReport(false);
      setError(null);
      setRaw(null);
    }
    onOpenChange(next);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!nameValid || busy || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(null);
    try {
      const created = await createToken(
        trimmed,
        agent.trim() || null,
        jobReport ? JOB_REPORT_SCOPES : MEMORY_SCOPES,
      );
      setRaw(created.token);
      // Only the list is refreshed. The raw token is not in the cache.
      await queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  };

  // Clipboard refused: put the text in a selection so it can be copied by hand.
  const selectRaw = () => {
    const box = rawRef.current;
    if (!box) return;
    box.focus();
    const range = document.createRange();
    range.selectNodeContents(box);
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  };

  return (
    <Dialog
      isOpen={open}
      onOpenChange={handleOpenChange}
      // While the raw token is on screen only the explicit "닫기" closes the dialog:
      // an outside click or Escape must not silently throw a just-created token away.
      purpose={busy || raw !== null ? "required" : "form"}
      width={520}
    >
      {raw === null ? (
        <form onSubmit={(e) => void submit(e)}>
          <Layout
            header={<DialogHeader title="새 토큰" subtitle="어디에 쓸 토큰인지 알아볼 수 있는 이름을 붙이세요." />}
            content={
              <LayoutContent>
                <div className="flex flex-col gap-4">
                  <TextInput
                    label={`이름 (필수, 1~${TOKEN_NAME_MAX}자)`}
                    description={`${trimmed.length}/${TOKEN_NAME_MAX}자`}
                    value={name}
                    onChange={(value) => setName(value)}
                    isDisabled={busy}
                    autoComplete="off"
                    status={
                      trimmed.length > TOKEN_NAME_MAX
                        ? { type: "error", message: `이름은 ${TOKEN_NAME_MAX}자까지입니다` }
                        : undefined
                    }
                  />
                  <TextInput
                    label="에이전트 (선택)"
                    value={agent}
                    onChange={(value) => setAgent(value)}
                    isDisabled={busy}
                    autoComplete="off"
                    placeholder="예: claude-code"
                  />
                  {isAdmin ? (
                    <CheckboxInput
                      label="예약 작업 보고 전용"
                      description="작업이 도는 컴퓨터가 시작과 끝을 '예약 작업' 화면에 알릴 때 씁니다. 컴퓨터마다 하나씩 만드세요. 이 토큰으로는 기억을 읽거나 쓸 수 없습니다."
                      value={jobReport}
                      onChange={(checked) => setJobReport(checked)}
                      isDisabled={busy}
                    />
                  ) : null}
                  {error ? (
                    <p role="alert" className="text-sm text-danger">
                      {error}
                    </p>
                  ) : null}
                </div>
              </LayoutContent>
            }
            footer={
              <LayoutFooter>
                <div className="flex w-full flex-wrap justify-end gap-2">
                  <Button label="취소" isDisabled={busy} onClick={() => handleOpenChange(false)} />
                  <Button
                    type="submit"
                    variant="primary"
                    label={busy ? "만드는 중입니다" : "만들기"}
                    isDisabled={!nameValid || busy}
                  />
                </div>
              </LayoutFooter>
            }
          />
        </form>
      ) : (
        <Layout
          header={
            <DialogHeader
              title="토큰을 만들었습니다"
              subtitle="이 창을 닫으면 다시 볼 수 없습니다. 닫기 전에 복사해 안전한 곳에 두세요."
            />
          }
          content={
            <LayoutContent>
              <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-2">
                  <span className="text-sm font-medium text-fg">토큰</span>
                  <div ref={rawRef} tabIndex={-1} className="outline-none">
                    <CodeBlock code={raw} hasCopyButton={false} />
                  </div>
                  <CopyButton text={raw} label="토큰 복사" onFail={selectRaw} />
                </div>
                <div className="rounded-md border border-line bg-raised p-3 text-xs text-fg-muted">
                  {jobReport ? (
                    <>
                      <p className="mb-1">작업이 도는 컴퓨터의 이 파일에 넣으세요 (권한 600)</p>
                      <code className="block font-mono break-all text-fg">~/.config/folio/jobs-token</code>
                    </>
                  ) : (
                    <>
                      <p className="mb-1">붙여 넣을 곳 예시</p>
                      <code className="block font-mono break-all text-fg">Authorization: Bearer &lt;토큰&gt;</code>
                      <code className="block font-mono break-all text-fg">주소: {origin ? memoryBaseUrl(origin) : ""}</code>
                    </>
                  )}
                </div>
              </div>
            </LayoutContent>
          }
          footer={
            <LayoutFooter>
              <div className="flex w-full justify-end">
                <Button label="닫기" variant="primary" onClick={() => handleOpenChange(false)} />
              </div>
            </LayoutFooter>
          }
        />
      )}
    </Dialog>
  );
}
