"use client";

import { PageHeader } from "@/components/app/page-header";

import { AccountRoles } from "./account-roles";

/**
 * Accounts and roles. The memory engine's own settings (AI providers, keys) live in
 * the deploy environment, not here.
 */
export function SettingsView() {
  return (
    <>
      <PageHeader title="설정" description="계정과 권한을 관리합니다. 기억 엔진 설정은 배포 환경 변수에 있습니다." />
      <AccountRoles />
    </>
  );
}
