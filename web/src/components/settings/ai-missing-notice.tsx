"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/app/notice";
import { useAiSettings } from "@/lib/api/ai";
import { useMe } from "@/lib/api/me";
import { permits } from "@/lib/rbac";

/** Tells an admin that the server has no AI yet, before they connect an agent whose talks would only pile up. */
export function AiMissingNotice() {
  return permits(useMe()?.role, "system:manage") ? <Missing /> : null;
}

function Missing() {
  const ai = useAiSettings().data;
  if (!ai || ai.fake || (ai.llm && ai.embed)) return null;
  return (
    <div className="mb-3">
      <Notice
        tone="warning"
        title="AI 키를 먼저 넣어 주세요"
        description="AI가 없으면 대화가 기억으로 정리되지 않습니다."
        action={
          <Button asChild size="sm">
            <Link href="/settings">AI 설정하기</Link>
          </Button>
        }
      />
    </div>
  );
}
