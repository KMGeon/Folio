"use client";

import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/app/page-header";

import { apiFetch } from "@/lib/api/client";

import { AccountRoles } from "./account-roles";
import { AiKeys } from "./ai-keys";
import { AiSettings } from "./ai-settings";

/** The AI models behind the memory and their keys (admins), accounts and roles (the master), then the version that is running. */
export function SettingsView() {
  return (
    <>
      <PageHeader title="설정" description="AI 모델과 API 키를 관리합니다." />
      {/* Side by side on a wide screen, once the second column has a card. */}
      <div className="grid items-start gap-3 xl:has-[>div>section]:grid-cols-2">
        <AiSettings />
        <div className="grid min-w-0 gap-3 empty:hidden">
          <AiKeys />
          <AccountRoles />
        </div>
      </div>
      <Version />
    </>
  );
}

function Version() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => apiFetch<{ version: string }>("/api/health") });
  if (!health.data) return null;
  return (
    <p className="mt-4 text-sm text-fg-muted">
      Folio {health.data.version} ·{" "}
      <a className="underline" href="https://github.com/KMGeon/Folio/releases" target="_blank" rel="noreferrer">
        새 버전 보기
      </a>
    </p>
  );
}
