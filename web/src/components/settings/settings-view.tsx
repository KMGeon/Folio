"use client";

import { PageHeader } from "@/components/app/page-header";

import { AccountRoles } from "./account-roles";
import { AiSettings } from "./ai-settings";

/** The AI models behind the memory (admins), then accounts and roles (the master). */
export function SettingsView() {
  return (
    <>
      <PageHeader title="설정" description="AI 모델과 계정을 관리합니다." />
      <AiSettings />
      <AccountRoles />
    </>
  );
}
