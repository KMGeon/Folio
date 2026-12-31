"use client";

import Link from "next/link";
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
import { HANDOFF_STYLES, handoffDoc, ownGuide, styleAvailable, suggestHandoffStyle, type HandoffStyle, type OwnGuide } from "@/lib/inbox/handoff";
import { isProgramGuess, recipients } from "@/lib/inbox/letters";
import { useSiteOrigin } from "@/lib/site-origin";

/**
 * Makes the Markdown instructions to paste into an agent's chat. The agent may not
 * exist yet (it appears once it connects under its name), so the name is typed, with the
 * known agents one click away; the ones switched off are not among them. The pull style needs the inbox signal address,
 * which is deployment configuration (`signalUrl`); without it the screen does not mention the style.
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
  /** In place of a document, for a program whose steps are elsewhere, until a style is picked by hand. */
  const [guide, setGuide] = useState<OwnGuide | null>(null);

  /** The style came from the name's words, not from anything the agent said. */
  const [byName, setByName] = useState(false);

  const pick = (agentName: string) => {
    setName(agentName);
    const agent = known.find((a) => a.name === agentName);
    const target = agent ?? { name: agentName, webhook: null };
    const suggested = suggestHandoffStyle(target);
    setGuide(ownGuide(target));
    setByName(!target.webhook && isProgramGuess(target));
    // With no clear fit, or a style this deployment cannot offer,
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
          value={guide ? "" : style}
          onChange={(next: HandoffStyle | "") => {
            if (!next) return;
            setStyle(next);
            setGuide(null);
            setByName(false);
          }}
          options={styles.map((s) => ({ value: s.style, label: s.label }))}
        />
        {guide ? null : <span className="text-xs text-fg-muted">{HANDOFF_STYLES.find((s) => s.style === style)?.example}</span>}
        {byName ? <span className="text-xs text-fg-muted">어느 프로그램인지 몰라 이름을 보고 고른 추천입니다. 다르면 바꾸세요.</span> : null}
      </div>
      {guide ? (
        <div className="flex flex-col items-start gap-2 rounded-md bg-raised p-3 text-sm">
          <p className="text-fg">
            이 에이전트는 {guide.program}에서 돕니다. 붙여 넣을 안내문은 따로 없으니 {guide.place}를 따라 하세요.
          </p>
          <Button variant="outline" size="sm" asChild>
            <Link href={guide.href} target="_blank">
              {guide.place} 열기
            </Link>
          </Button>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-fg">안내문 ({agent || "이름 없음"} · Markdown)</span>
            <CopyButton text={doc} label="안내문 복사" onFail={selectDoc} />
          </div>
          <div ref={docRef} className="max-h-[48vh] shrink-0 overflow-y-auto rounded-md" data-testid="handoff-doc">
            <CodeBlock code={doc} language="markdown" hasCopyButton={false} />
          </div>
        </>
      )}
    </Modal>
  );
}
