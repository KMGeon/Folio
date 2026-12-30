"use client";

import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { FilterChip } from "@/components/app/filter-chip";
import { Modal } from "@/components/app/modal";
import { Segmented } from "@/components/app/segmented";
import { TextField } from "@/components/app/text-field";
import { CodeBlock } from "@/components/app/code-block";
import { CopyButton } from "@/components/app/copy-button";
import type { InboxAgent } from "@/lib/api/inbox";
import { useSite } from "@/lib/api/me";
import { HANDOFF_STYLES, handoffDoc, styleAvailable, suggestHandoffStyle, type HandoffStyle } from "@/lib/inbox/handoff";
import { recipients } from "@/lib/inbox/letters";
import { useSiteOrigin } from "@/lib/site-origin";

/**
 * Makes the Markdown instructions to paste into an agent's chat. The agent may not
 * exist yet (it appears once it connects under its name), so the name is typed, with the
 * known agents one click away; the ones switched off are not among them. The pull style needs the inbox signal address,
 * which is deployment configuration (`signalUrl`); without it the style is not offered.
 */
export function HandoffDialog({
  open,
  onOpenChange,
  agents,
  initialAgent,
  signalUrl,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  agents: InboxAgent[];
  initialAgent: string | null;
  signalUrl: string | null;
}) {
  const origin = useSiteOrigin();
  const site = useSite();
  const targets = { base: origin ?? "", signalUrl, owner: site.owner_name, desk: site.human_desk };
  const styles = HANDOFF_STYLES.filter((s) => styleAvailable(s.style, targets));
  const known = recipients(agents);
  const docRef = useRef<HTMLDivElement>(null);
  const [name, setName] = useState("");
  const [style, setStyle] = useState<HandoffStyle>(styles[0].style);

  const pick = (agentName: string) => {
    setName(agentName);
    const agent = known.find((a) => a.name === agentName);
    const suggested = suggestHandoffStyle(agent ?? { name: agentName, webhook: null });
    // With no clear fit, or a style this deployment cannot offer (the note below says why),
    // the dialog starts from the first style it offers and the reader picks.
    setStyle(suggested && styleAvailable(suggested, targets) ? suggested : styles[0].style);
  };

  // Each opening starts from the agent picked on the screen.
  const [wasOpen, setWasOpen] = useState(false);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open) {
      pick((known.find((a) => a.name === initialAgent) ?? known[0])?.name ?? "");
    }
  }

  const agent = name.trim();
  const doc = origin ? handoffDoc(style, agent || "에이전트", targets) : "";

  const selectDoc = () => {
    const box = docRef.current;
    if (!box) return;
    const range = document.createRange();
    range.selectNodeContents(box);
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  };

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      width="lg"
      title="에이전트에 붙일 안내문"
      description="에이전트와 받는 방식을 고르면, 그 에이전트 채팅에 그대로 붙여 넣을 안내문이 만들어집니다. 토큰 같은 비밀값은 들어 있지 않습니다."
      footer={<Button onClick={() => onOpenChange(false)}>닫기</Button>}
    >
      <div className="flex flex-col gap-2">
        <TextField
          label="에이전트 이름"
          description="프로그램이 스스로 밝힐 이름이고, 편지 주소가 됩니다. 영어 소문자·숫자·하이픈으로 40자까지."
          value={name}
          autoComplete="off"
          placeholder="예: research-bot"
          onChange={setName}
        />
        {known.length ? (
          <div role="group" aria-label="연결된 에이전트" className="flex flex-wrap gap-1.5">
            {known.map((a) => (
              <FilterChip key={a.name} label={a.name} active={agent === a.name} onClick={() => pick(a.name)} />
            ))}
          </div>
        ) : null}
      </div>
      <div className="flex flex-col gap-1.5">
        <Segmented
          label="받는 방식"
          size="default"
          value={style}
          onChange={setStyle}
          options={styles.map((s) => ({ value: s.style, label: s.label }))}
        />
        <span className="text-xs text-fg-muted">{HANDOFF_STYLES.find((s) => s.style === style)?.example}</span>
        {signalUrl === null ? (
          <span className="text-xs text-fg-muted">
            가져가기 훅은 이 folio에 우편함 신호 주소(FOLIO_INBOX_SIGNAL_URL)가 설정되지 않아 고를 수 없습니다.
          </span>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium text-fg">안내문 ({agent || "이름 없음"} · Markdown)</span>
        <CopyButton text={doc} label="안내문 복사" onFail={selectDoc} />
      </div>
      <div ref={docRef} className="max-h-[48vh] shrink-0 overflow-y-auto rounded-md" data-testid="handoff-doc">
        <CodeBlock code={doc} language="markdown" hasCopyButton={false} />
      </div>
    </Modal>
  );
}
