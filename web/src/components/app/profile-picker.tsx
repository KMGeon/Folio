"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useProfiles } from "@/lib/api/memory";
import { PROFILE_PARAM, hasProfileParam, searchWithProfile } from "@/lib/profile-param";
import { useHydrated } from "@/lib/use-hydrated";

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
  // Pages and the search by meaning read "no choice" as the account's own profile, the others as all of them.
  const single = pathname === "/pages" || search.get("tab") === "recall";
  return (
    <select
      aria-label="칸"
      value={value}
      onChange={(e) => router.replace(`${pathname}${searchWithProfile(search.toString(), e.target.value)}`, { scroll: false })}
      className="h-7 max-w-28 min-w-0 rounded-md border border-line bg-surface px-2 text-[13px] text-fg outline-none focus-visible:ring-2 focus-visible:ring-fg sm:max-w-44"
    >
      <option value="">{single ? "기본 칸" : "전체 칸"}</option>
      {names.map((name) => (
        <option key={name} value={name}>
          {name}
        </option>
      ))}
    </select>
  );
}
