"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useProfiles } from "@/lib/api/memory";
import { HOME_PATH } from "@/lib/auth-routes";
import { PROFILE_PARAM, hasProfileParam, searchWithProfile } from "@/lib/profile-param";
import { useHydrated } from "@/lib/use-hydrated";

import { SelectField } from "./select-field";

/**
 * Which profile the screen is about, in the top bar of the screens that have one
 * (lib/profile-param.ts). The choice lives in the address. Hidden while there is only one to pick.
 */
export function ProfilePicker() {
  const pathname = usePathname();
  // The menu may already hold the profiles when this part hydrates; the server HTML never does.
  const hydrated = useHydrated();
  return hydrated && hasProfileParam(pathname) ? <Picker pathname={pathname} /> : null;
}

function Picker({ pathname }: { pathname: string }) {
  const router = useRouter();
  const search = useSearchParams();
  const names = (useProfiles().data ?? []).map((p) => p.name);
  const value = search.get(PROFILE_PARAM) ?? "";
  // An address may name a profile that is not in the list (yet): it stays visible, and can be left.
  if (value && !names.includes(value)) names.push(value);
  if (names.length < 2 && !value) return null;
  // Pages and an asked question read "no choice" as the account's own profile, home as all of them.
  const single = pathname !== HOME_PATH;
  return (
    <SelectField
      label="칸"
      hideLabel
      size="sm"
      value={value}
      options={[{ value: "", label: single ? "기본 칸" : "전체 칸" }, ...names.map((name) => ({ value: name, label: name }))]}
      onChange={(next) => router.replace(`${pathname}${searchWithProfile(search.toString(), next)}`, { scroll: false })}
      className="max-w-28 sm:max-w-44"
    />
  );
}
