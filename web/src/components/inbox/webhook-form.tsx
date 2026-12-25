"use client";

import { FlaskConical, Pencil, Save, Trash2 } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { TextField } from "@/components/app/text-field";
import { CodeBlock } from "@/components/app/code-block";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { CopyButton } from "@/components/app/copy-button";
import { Notice } from "@/components/app/notice";
import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { deleteWebhook, saveWebhook, testWebhook, type InboxAgent, type WebhookTest } from "@/lib/api/inbox";
import { formatDateTime, formatRelative } from "@/lib/format";

/** A problem with the address as typed, before asking the server (which checks more). */
export function webhookUrlProblem(url: string): string | null {
  const trimmed = url.trim();
  if (!trimmed) return "주소를 넣어 주세요";
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return "https:// 로 시작하는 주소를 넣어 주세요";
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return "https:// 로 시작하는 주소를 넣어 주세요";
  return null;
}

/** "성공 · 응답 200" or "실패 · 응답 401 · 서명이 맞지 않습니다". */
export function testSummary(result: WebhookTest): string {
  const parts = [result.ok ? "성공" : "실패"];
  parts.push(result.status == null ? "응답 없음" : `응답 ${result.status}`);
  if (result.detail) parts.push(result.detail);
  return parts.join(" · ");
}

/**
 * An agent's webhook: the address folio pushes each letter to. Saving makes a new
 * signing secret that is shown once, here only (never cached or stored); the parent
 * keys this form by agent, so the secret goes away with a different pick.
 */
export function WebhookForm({ agent, onChanged }: { agent: InboxAgent; onChanged: () => void }) {
  const hook = agent.webhook;
  const secretRef = useRef<HTMLDivElement>(null);
  const [editing, setEditing] = useState(false);
  const [url, setUrl] = useState(hook?.url ?? "");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState<"save" | "test" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [test, setTest] = useState<WebhookTest | null>(null);
  const [removing, setRemoving] = useState(false);

  const problem = webhookUrlProblem(url);
  const showForm = !hook || editing;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (problem || busy) return;
    setBusy("save");
    setError(null);
    setTest(null);
    try {
      const saved = await saveWebhook(agent.name, url.trim());
      setSecret(saved.secret);
      setEditing(false);
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const runTest = async () => {
    if (busy) return;
    setBusy("test");
    setError(null);
    try {
      setTest(await testWebhook(agent.name));
      onChanged();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    await deleteWebhook(agent.name);
    setSecret(null);
    setTest(null);
    setUrl("");
    onChanged();
    notify.success(`${agent.name}의 웹훅을 껐습니다`, "이제 편지는 에이전트가 가져갈 때만 전해집니다");
  };

  // Clipboard refused: select the secret so it can be copied by hand.
  const selectSecret = () => {
    const box = secretRef.current;
    if (!box) return;
    box.focus();
    const range = document.createRange();
    range.selectNodeContents(box);
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  };

  return (
    <div className="flex flex-col gap-3">
      {secret ? (
        <div className="flex flex-col gap-2">
          <Notice
            tone="warning"
            title="서명 비밀값은 지금 한 번만 보입니다"
            description="이 화면을 떠나면 다시 볼 수 없습니다. 복사해 안전한 곳에 보관하고, 에이전트의 웹훅 설정에 쓰세요. 채팅창에는 붙여 넣지 마세요."
          />
          <div ref={secretRef} tabIndex={-1} className="outline-none">
            <CodeBlock code={secret} hasCopyButton={false} />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CopyButton text={secret} label="비밀값 복사" onFail={selectSecret} />
            <Button variant="outline" size="sm" onClick={() => setSecret(null)}>
              옮겨 두었습니다
            </Button>
          </div>
        </div>
      ) : null}

      {hook && !editing ? (
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
          <dt className="text-fg-muted">주소</dt>
          <dd className="font-mono text-[13px] break-all text-fg">{hook.url}</dd>
          <dt className="text-fg-muted">등록</dt>
          <dd className="text-fg tabular-nums">{formatDateTime(hook.created_at)}</dd>
          <dt className="text-fg-muted">마지막 전달</dt>
          <dd className="text-fg tabular-nums">
            {hook.last_delivered_at
              ? `${formatRelative(hook.last_delivered_at)} · 응답 ${hook.last_status ?? "없음"}`
              : hook.last_status != null
                ? `응답 ${hook.last_status}`
                : "아직 없음"}
          </dd>
        </dl>
      ) : null}

      {showForm ? (
        <form onSubmit={(e) => void save(e)} className="flex flex-col gap-2">
          <TextField
            label="웹훅 주소"
            description="편지가 오면 folio가 이 주소로 바로 보냅니다. 공개 주소나 Tailscale 주소를 넣으세요."
            value={url}
            placeholder="https://hermes.example/webhooks/folio-inbox"
            autoComplete="off"
            disabled={busy !== null}
            onChange={setUrl}
            error={touched && problem ? problem : undefined}
          />
          <div className="flex flex-wrap gap-2">
            <Button size="sm" type="submit" disabled={busy !== null}>
              <Save aria-hidden />
              {busy === "save" ? "저장하는 중입니다" : hook ? "새 주소 저장" : "웹훅 켜기"}
            </Button>
            {hook ? (
              <Button variant="outline" size="sm" disabled={busy !== null} onClick={() => setEditing(false)}>
                취소
              </Button>
            ) : null}
          </div>
          {hook ? <p className="text-xs text-fg-muted">새 주소를 저장하면 비밀값도 새로 만들어집니다. 에이전트 설정도 함께 바꿔 주세요.</p> : null}
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={busy !== null}
            onClick={() => void runTest()}
          >
            <FlaskConical aria-hidden />
            {busy === "test" ? "보내는 중입니다" : "시험 보내기"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={busy !== null}
            onClick={() => {
              setUrl(hook?.url ?? "");
              setEditing(true);
            }}
          >
            <Pencil aria-hidden />
            주소 바꾸기
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={busy !== null}
            onClick={() => setRemoving(true)}
          >
            <Trash2 aria-hidden />
            웹훅 끄기
          </Button>
        </div>
      )}

      {test ? (
        <p role="status" className={test.ok ? "text-sm text-brand" : "text-sm text-danger"}>
          시험 보내기 {testSummary(test)}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}

      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title="웹훅을 끌까요?"
        description={`${agent.name}에게 편지를 바로 보내지 않게 됩니다. 편지는 우편함에 남고, 에이전트가 가져가 확인할 수 있습니다.`}
        confirmLabel="웹훅 끄기"
        onConfirm={remove}
      />
    </div>
  );
}
