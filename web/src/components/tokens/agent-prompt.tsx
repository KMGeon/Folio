"use client";

import { BookOpen, FileText } from "lucide-react";
import Link from "next/link";

import { CopyButton } from "@/components/app/copy-button";
import { Section } from "@/components/app/section";
import { Button } from "@/components/ui/button";
import { buildLlmsTxt } from "@/lib/api-docs";
import { useSiteOrigin } from "@/lib/site-origin";

/** What to tell an agent once it has its token: the text of /llms.txt, which it cannot open without a session. */
export function AgentPrompt() {
  const origin = useSiteOrigin();
  if (!origin) return null;
  return (
    <Section title="LLM 프롬프트" className="mt-3">
      <p className="mb-3 text-[13px] text-fg-muted">
        플러그인이나 MCP를 쓰지 않는 AI에게 토큰과 함께 붙여 넣으세요. folio에 기억을 넣고 찾는 방법과 모든 주소가 들어 있습니다.
        토큰은 들어 있지 않습니다.
      </p>
      <div className="flex flex-wrap gap-2">
        <CopyButton text={buildLlmsTxt(origin)} label="프롬프트 복사" />
        <Button variant="ghost" size="sm" asChild>
          <Link href="/llms.txt" target="_blank">
            <FileText aria-hidden />
            내용 보기
          </Link>
        </Button>
        <Button variant="ghost" size="sm" asChild>
          <Link href="/docs/api" target="_blank">
            <BookOpen aria-hidden />
            API 문서
          </Link>
        </Button>
      </div>
    </Section>
  );
}
