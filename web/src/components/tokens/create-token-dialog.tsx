"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Modal } from "@/components/app/modal";
import { TextField } from "@/components/app/text-field";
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
 * What to do with a new token. Programs with a plugin are sent to 시작하기: their command is not on
 * a terminal's PATH, so it differs from one to the next. The link opens a new tab, or the token
 * would be lost with this window.
 */
function NextSteps({ origin, pinned }: { origin: string; pinned: string | null }) {
  const code = "block font-mono break-words text-fg";
  const name = pinned ?? "<이름>";
  return (
    <div className="flex flex-col gap-3">
      <p>
        {pinned ? (
          <>
            이 토큰은 <span className="font-mono wrap-anywhere text-fg">{pinned}</span> 이름으로만 쓸 수 있습니다. 프로그램의 에이전트 이름도 똑같이
            정하세요. 다르면 서버가 거절합니다.
          </>
        ) : (
          "이 토큰 하나를 여러 프로그램이 함께 씁니다. 에이전트는 프로그램마다 정하는 이름으로 구별됩니다."
        )}
      </p>
      <div className="flex flex-col items-start gap-1.5">
        <p>Claude Code, Codex 같은 플러그인: 프로그램마다 명령이 다릅니다</p>
        <Button variant="outline" size="sm" asChild>
          <Link href="/start" target="_blank">
            시작하기 열기
          </Link>
        </Button>
      </div>
      <div>
        <p className="mb-1">명령줄 (pip으로 설치했을 때)</p>
        <code className={code}>{`folio-memory login --server ${origin} --agent ${name}`}</code>
      </div>
      <div>
        <p className="mb-1">직접 부를 때</p>
        <code className={code}>주소: {origin ? memoryBaseUrl(origin) : ""}</code>
        <code className={code}>{"Authorization: Bearer <토큰>"}</code>
        <code className={code}>{`X-Agent-Id: ${name}`}</code>
      </div>
    </div>
  );
}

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
  const jobId = useId();
  const [jobReport, setJobReport] = useState(false);
  const isAdmin = permits(useMe()?.role, "system:manage");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [raw, setRaw] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);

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
        jobReport ? null : agent.trim() || null,
        jobReport ? JOB_REPORT_SCOPES : MEMORY_SCOPES,
      );
      setRaw(created.token);
      setPinned(created.agent);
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

  if (raw !== null) {
    return (
      <Modal
        open={open}
        onOpenChange={handleOpenChange}
        // Only the explicit "닫기" closes it: an outside click or Escape must not
        // silently throw a just-created token away.
        locked
        isAlert
        title="토큰을 만들었습니다"
        description="이 창을 닫으면 다시 볼 수 없습니다. 닫기 전에 복사해 안전한 곳에 두세요."
        footer={<Button onClick={() => handleOpenChange(false)}>닫기</Button>}
      >
        <div className="flex flex-col gap-2">
          <span className="text-sm font-medium text-fg">토큰</span>
          <div ref={rawRef} tabIndex={-1} className="outline-none">
            <CodeBlock code={raw} hasCopyButton={false} />
          </div>
          <CopyButton text={raw} label="토큰 복사" onFail={selectRaw} />
        </div>
        <div className="rounded-md bg-raised p-3 text-xs text-fg-muted">
          {jobReport ? (
            <>
              <p className="mb-1">작업이 도는 컴퓨터의 이 파일에 넣으세요 (권한 600)</p>
              <code className="block font-mono break-all text-fg">~/.config/folio/jobs-token</code>
            </>
          ) : (
            <NextSteps origin={origin ?? ""} pinned={pinned} />
          )}
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      open={open}
      onOpenChange={handleOpenChange}
      locked={busy}
      title="새 토큰"
      description="토큰은 folio에 들어오는 열쇠입니다. 하나를 여러 프로그램이 함께 쓸 수 있습니다."
      onSubmit={(e) => void submit(e)}
      footer={
        <>
          <Button variant="outline" disabled={busy} onClick={() => handleOpenChange(false)}>
            취소
          </Button>
          <Button type="submit" disabled={!nameValid || busy}>
            {busy ? "만드는 중입니다" : "만들기"}
          </Button>
        </>
      }
    >
      <TextField
        label={`이름 (필수, 1~${TOKEN_NAME_MAX}자)`}
        description={`${trimmed.length}/${TOKEN_NAME_MAX}자`}
        value={name}
        onChange={setName}
        disabled={busy}
        autoComplete="off"
        error={trimmed.length > TOKEN_NAME_MAX ? `이름은 ${TOKEN_NAME_MAX}자까지입니다` : undefined}
      />
      {/* It speaks for no agent, so there is none to pin. */}
      {jobReport ? null : (
        <TextField
          label="에이전트 고정 (선택)"
          description="비워 두면 이 토큰을 쓰는 프로그램이 자기 이름을 밝힙니다. 적으면 이 토큰은 그 이름으로만 쓸 수 있습니다."
          value={agent}
          onChange={setAgent}
          disabled={busy}
          autoComplete="off"
          placeholder="예: laptop"
        />
      )}
      {isAdmin ? (
        <div className="flex items-start gap-2">
          <Checkbox
            id={jobId}
            checked={jobReport}
            onCheckedChange={(on) => setJobReport(on === true)}
            disabled={busy}
            aria-describedby={`${jobId}-note`}
            className="mt-px"
          />
          <div className="flex flex-col gap-1">
            <Label htmlFor={jobId}>예약 작업 보고 전용</Label>
            <p id={`${jobId}-note`} className="text-xs text-fg-muted">
              작업이 도는 컴퓨터가 시작과 끝을 &lsquo;예약 작업&rsquo; 화면에 알릴 때 씁니다. 컴퓨터마다 하나씩 만드세요. 이 토큰으로는
              기억을 읽거나 쓸 수 없습니다.
            </p>
          </div>
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </Modal>
  );
}
