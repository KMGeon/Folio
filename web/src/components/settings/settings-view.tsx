"use client";

import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/app/page-header";

import { apiFetch } from "@/lib/api/client";

import { AccountRoles } from "./account-roles";
import { AiSettings } from "./ai-settings";

/** Cards as wide as the screen, one under the other: the AI models and their keys (admins), then accounts and roles (the master). */
export function SettingsView() {
  return (
    <>
      <PageHeader title="설정" description="기억을 정리하고 찾는 AI와 그 키를 관리합니다." actions={<Version />} />
      <div className="flex flex-col gap-3">
        <AiSettings />
        <AccountRoles />
      </div>
    </>
  );
}

/** The version that is running. */
function Version() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => apiFetch<{ version: string }>("/api/health") });
  if (!health.data) return null;
  return (
    <p className="text-sm text-fg-muted">
      Folio {health.data.version}{" "}
      <a className="underline" href="https://github.com/KMGeon/Folio/releases" target="_blank" rel="noreferrer">
        새 버전 보기
      </a>
    </p>
  );
}
