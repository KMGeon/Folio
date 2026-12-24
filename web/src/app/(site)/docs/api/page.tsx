import type { Metadata } from "next";

import { ApiReference } from "@/components/api-docs/api-docs-view";

export const metadata: Metadata = { title: "API 문서", description: "에이전트가 토큰으로 부르는 주소 모음" };

export default function PublicApiDocsPage() {
  return (
    <>
      <h1 className="text-[26px] leading-[1.3] font-bold">API 문서</h1>
      <p className="mt-2 mb-8 text-base text-fg-muted">에이전트와 스크립트가 토큰으로 부르는 주소입니다.</p>
      <ApiReference />
    </>
  );
}
