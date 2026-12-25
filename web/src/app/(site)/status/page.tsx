import type { Metadata } from "next";

import { WRAP } from "@/components/landing/parts";
import { PageBanner } from "@/components/site/page-banner";
import { StatusView } from "@/components/site/status-view";

export const metadata: Metadata = { title: "상태", description: "이 folio 서버가 지금 답하는지" };

export default function StatusPage() {
  return (
    <>
      <PageBanner
        title={["지금 잘", "돌고 있나요?"]}
        lead="지금 보고 있는 이 서버가 답하는지 30초마다 확인합니다. 지난 기록은 남기지 않습니다."
        scene="status"
        picture="에이전트들 곁을 지나며 안부를 묻는 다람쥐"
      />
      <div className={WRAP}>
        <div className="mx-auto mt-14 max-w-3xl">
          <StatusView />
        </div>
      </div>
    </>
  );
}
