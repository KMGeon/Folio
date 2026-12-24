"use client";

import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/app/page-header";

import { apiFetch } from "@/lib/api/client";

import { AccountRoles } from "./account-roles";
import { AiSettings } from "./ai-settings";

/** The AI models behind the memory (admins), accounts and roles (the master), then the version that is running. */
export function SettingsView() {
  return (
    <>
      <PageHeader title="설정" description="AI 모델과 계정을 관리합니다." />
      <AiSettings />
      <AccountRoles />
      <Version />
    </>
  );
}

function Version() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => apiFetch<{ version: string }>("/api/health") });
  if (!health.data) return null;
  return (
    <p className="mt-8 text-sm text-fg-muted">
      Folio {health.data.version} ·{" "}
      <a className="underline" href="https://github.com/KMGeon/Folio/releases" target="_blank" rel="noreferrer">
        새 버전 보기
      </a>
    </p>
  );
}
