"use client";

import type { ReactNode } from "react";

import { Notice } from "@/components/app/notice";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import type { AiSettings as Ai, ProviderId } from "@/lib/api/ai";
import { formatNumber } from "@/lib/format";

import { hasKey, nameOf, refuses } from "./ai-parts";
import { keyRows } from "./ai-rows";

type Props = { ai: Ai; onSetup: () => void; onEditKey: (provider: ProviderId) => void; /** The button that asks the companies again. */ check: ReactNode };

/** What stands in the way, over the tables: a company still to pick, work that stopped, an index being rebuilt. */
export function AiNotices({ ai, onSetup, onEditKey, check }: Props) {
  return (
    <>
      <Unfinished ai={ai} onSetup={onSetup} />
      <Stopped ai={ai} onEditKey={onEditKey} />
      <Refused ai={ai} onEditKey={onEditKey} check={check} />
      {ai.switching ? <Switching switching={ai.switching} /> : null}
    </>
  );
}

function Unfinished({ ai, onSetup }: { ai: Ai; onSetup: () => void }) {
  if (ai.llm && ai.embed) return null;
  const [title, description] =
    !ai.llm && !ai.embed
      ? ["AI 회사를 골라 시작하세요", "회사를 고르고 키를 넣으면 정리와 검색이 함께 켜집니다."]
      : ai.embed
        ? ["정리용 모델이 없습니다", "새 대화가 기억으로 정리되지 않고 기다립니다."]
        : ["검색용 모델이 없습니다", "새 기억을 저장할 수 없고, 검색은 같은 낱말만 찾습니다."];
  return <Notice tone="warning" title={title} description={description} action={<Button onClick={onSetup}>회사 고르기</Button>} />;
}

/** Work whose company has no key that opens. One notice for all of them; its button goes to the first. */
function Stopped({ ai, onEditKey }: { ai: Ai; onEditKey: (provider: ProviderId) => void }) {
  const stopped = keyRows(ai).filter((row) => row.works.length && !hasKey(ai, row.provider.id));
  if (!stopped.length) return null;
  const [{ provider: first }] = stopped;
  const isBroken = stopped.some((row) => row.state === "broken");
  return (
    <Notice
      isAlert
      tone="destructive"
      title={`${stopped.map((row) => nameOf(row.provider)).join(", ")} 키${isBroken ? "를 열 수 없습니다" : "가 없습니다"}`}
      description={`멈춘 일: ${stopped.flatMap((row) => row.works).join(", ")}. 키를 다시 넣으면 기다리던 일부터 이어서 합니다.`}
      action={ai.can_save_keys ? <Button onClick={() => onEditKey(first.id)}>{nameOf(first)} 키 다시 넣기</Button> : null}
    />
  );
}

/** Work whose company has the key and says no. One notice a company: each is put right in its own place. */
function Refused({ ai, onEditKey, check }: Omit<Props, "onSetup">) {
  return keyRows(ai)
    .filter((row) => row.works.length && hasKey(ai, row.provider.id) && refuses(row.provider))
    .map(({ provider, works, state }) => {
      const stopped = `멈춘 일: ${works.join(", ")}.`;
      return state === "no_credit" ? (
        <Notice
          key={provider.id}
          isAlert
          tone="destructive"
          title={`${nameOf(provider)} 잔액이 없거나 지출 한도에 닿았습니다`}
          description={`${stopped} 그 회사의 결제 화면에서 채운 뒤 지금 확인을 누르면 기다리던 일부터 이어서 합니다.`}
          action={check}
        />
      ) : (
        <Notice
          key={provider.id}
          isAlert
          tone="destructive"
          title={`${nameOf(provider)}에서 키를 거절했습니다`}
          description={`${stopped} 만료되었거나 지운 키인지 보고 새 키를 넣어 주세요.`}
          action={ai.can_save_keys ? <Button onClick={() => onEditKey(provider.id)}>{nameOf(provider)} 새 키 넣기</Button> : check}
        />
      );
    });
}

function Switching({ switching: s }: { switching: NonNullable<Ai["switching"]> }) {
  return (
    <div role="status">
      <Notice
        tone={s.error ? "warning" : "info"}
        title={s.error ? "검색 색인을 만들다 잠시 멈췄습니다" : "검색 색인을 다시 만드는 중입니다"}
        description={
          <>
            {s.model}, {formatNumber(s.done)} / {formatNumber(s.total)} 조각. 끝날 때까지는 지금 모델로 검색합니다.
            {s.error ? <span className="block break-words text-fg">자동으로 다시 시도합니다: {s.error}</span> : null}
            <Progress aria-label="색인 다시 만들기" className="mt-2" value={Math.min(100, (100 * s.done) / Math.max(s.total, 1))} />
          </>
        }
      />
    </div>
  );
}
