import type { Metadata } from "next";

import { StatusView } from "@/components/site/status-view";

export const metadata: Metadata = { title: "상태", description: "이 folio 서버가 지금 답하는지" };

export default function StatusPage() {
  return (
    <div className="mx-auto max-w-3xl pt-10 lg:pt-16">
      <h1 className="text-[26px] leading-[1.3] font-bold">상태</h1>
      <p className="mt-2 mb-8 text-base text-fg-muted">
        지금 보고 있는 이 서버가 답하는지 30초마다 확인합니다. 지난 기록은 남기지 않습니다.
      </p>
      <StatusView />
    </div>
  );
}
