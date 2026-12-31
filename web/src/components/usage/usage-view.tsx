"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { Segmented } from "@/components/app/segmented";
import { ErrorState, LoadingState } from "@/components/app/states";
import { ViewTabs } from "@/components/app/view-tabs";
import { useUsage, useUsageAgents } from "@/lib/api/memory";
import { calendarDay } from "@/lib/format";

import { AgentsTab } from "./agents-tab";
import { CostTab } from "./cost-tab";
import { OverviewTab } from "./overview-tab";
import { drawnDays, shortDay } from "./usage-stats";

const SPANS = [7, 30, 90];

const TABS = [
  { key: "overview", label: "한눈에" },
  { key: "agents", label: "에이전트" },
  { key: "cost", label: "AI 비용" },
] as const;
type Tab = (typeof TABS)[number]["key"];

/**
 * 사용량: what the memory costs, who uses it and how (`GET /api/usage`, `GET /api/usage/agents`).
 * The tab lives in the address; the span stays as the tabs change.
 */
export function UsageView() {
  const pathname = usePathname();
  const asked = useSearchParams().get("tab");
  const tab: Tab = TABS.find((t) => t.key === asked)?.key ?? "overview";
  const [span, setSpan] = useState(30);
  const usage = useUsage(span);
  const agents = useUsageAgents(span);
  // The first tab is about both; what it says about agents can come later or not at all.
  const main = tab === "agents" ? agents : usage;
  const days = usage.data ? drawnDays(calendarDay(new Date()), span, usage.data.first_day) : [];
  const drawn = tab === "agents" ? agents.data?.days : usage.data && days;

  return (
    <>
      <PageHeader title="사용량" />
      <ViewTabs
        label="사용량 보기"
        tabs={TABS.map((t) => ({ href: t.key === "overview" ? pathname : `${pathname}?tab=${t.key}`, label: t.label, isCurrent: t.key === tab }))}
        actions={
          <Segmented label="기간" value={String(span)} onChange={(v) => setSpan(Number(v))} options={SPANS.map((d) => ({ value: String(d), label: `${d}일` }))} />
        }
      />
      {main.isPending ? (
        <LoadingState />
      ) : main.isError ? (
        <ErrorState error={main.error} onRetry={() => void main.refetch()} />
      ) : (
        <div className="flex flex-col gap-3">
          {tab === "agents" && agents.data ? <AgentsTab data={agents.data} /> : null}
          {tab === "cost" && usage.data ? <CostTab usage={usage.data} days={days} /> : null}
          {tab === "overview" && usage.data ? <OverviewTab usage={usage.data} days={days} agents={agents} pathname={pathname} /> : null}
          {drawn && drawn.length < span ? (
            <p className="text-[12px] text-fg-muted">{shortDay(drawn[0])}부터 기록이 있어 그날부터 그립니다.</p>
          ) : null}
        </div>
      )}
    </>
  );
}
